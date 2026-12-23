from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Count, F, Max, Q, Sum
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from categories.models import AbstractCategory
from chat.models import ChatRoomModel, ChatRoomQuerySet

User = settings.AUTH_USER_MODEL


class Category(AbstractCategory):
    slug = models.SlugField(max_length=64, unique=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta(AbstractCategory.Meta):
        ordering = ("order", "name")

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            while Category.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)


class TaskQuerySet(ChatRoomQuerySet):
    def in_realization(self):
        """Active activities currently worked on — the canonical 'W realizacji' rule shared with meetings."""
        return self.filter(status=Task.Status.ACTIVE, phase=Task.Phase.REALIZATION)

    def with_metrics(self):
        return self.annotate(
            votes_up=Count("votes", filter=Q(votes__value=TaskVote.Value.UP), distinct=True),
            votes_down=Count("votes", filter=Q(votes__value=TaskVote.Value.DOWN), distinct=True),
            eval_success=Count("evaluations", filter=Q(evaluations__value=TaskEvaluation.Value.SUCCESS), distinct=True),
            eval_failure=Count("evaluations", filter=Q(evaluations__value=TaskEvaluation.Value.FAILURE), distinct=True),
        ).annotate(votes_score=F("votes_up") - F("votes_down"))

    def with_chat_count(self):
        return self.annotate(chat_msg_count=Count("chat_room__messages", distinct=True))

    def with_user_vote(self, user):
        """Annotate `user_vote_value` — the user's vote on each task (None when absent)."""
        return self.annotate(user_vote_value=Max("votes__value", filter=Q(votes__user=user)))


class Task(ChatRoomModel, models.Model):
    REALIZATION_VOTE_THRESHOLD = 2

    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")
        REJECTED = "rejected", _("Rejected")

    class Phase(models.TextChoices):
        PROPOSAL = "proposal", _("Proposal")
        REALIZATION = "realization", _("Realization")

    title = models.CharField(max_length=200)
    description = models.TextField()
    notes = models.TextField(blank=True, default="", verbose_name=_("Notes"))
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    phase = models.CharField(max_length=16, choices=Phase.choices, default=Phase.PROPOSAL)
    cost_estimate = models.CharField(max_length=255, blank=True, default="", verbose_name=_("Estimated cost and currency"))
    required_people = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name=_("People required"))
    requires_external_approval = models.BooleanField(null=True, blank=True, verbose_name=_("External approval required"))
    success_criteria = models.TextField(blank=True, verbose_name=_("Success criteria"))
    due_date = models.DateField(null=True, blank=True, verbose_name=_("Due date"))
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="tasks_created", null=True, blank=True)
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, related_name="tasks_assigned", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Nowe działania używają trybu zespołowego: koordynator decyduje, kto może pisać w czacie.
    team_mode = models.BooleanField(default=False, verbose_name=_("Team mode"))
    approved_helpers = models.ManyToManyField(User, related_name="tasks_approved", blank=True, verbose_name=_("Approved helpers"))

    objects = TaskQuerySet.as_manager()

    class Meta:
        ordering = ("-updated_at",)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    @property
    def is_active(self) -> bool:
        return self.status == self.Status.ACTIVE

    def get_chat_room_title(self):
        return f"Task #{self.id}: {self.title}"[:90]

    def is_user_helper(self, user):
        """Return True if the user clicked "I want to help" (TaskVote.Value.UP)."""
        if not user or not user.is_authenticated:
            return False
        return self.votes.filter(user=user, value=TaskVote.Value.UP).exists()

    def is_user_approved(self, user):
        """Return True if the coordinator approved this user as a team member."""
        if not user or not user.is_authenticated:
            return False
        if self.assigned_to_id == user.id:
            return True
        return self.approved_helpers.filter(id=user.id).exists()

    def is_user_active_team_member(self, user):
        return self.is_active and self.is_user_approved(user)

    def can_edit_notes(self, user):
        return self.is_user_active_team_member(user)

    def get_team_size(self):
        coordinator_count = int(self.assigned_to_id is not None)
        helper_count = self.approved_helpers.exclude(pk=self.assigned_to_id).count() if self.assigned_to_id else self.approved_helpers.count()
        return coordinator_count + helper_count

    def sync_realization_phase(self):
        """Keep an active task's phase aligned with its vote and approved-team requirements."""
        if not self.pk:
            return False

        with transaction.atomic():
            task = Task.objects.select_for_update().get(pk=self.pk)
            if not task.is_active:
                self.phase = task.phase
                return False

            vote_score = task.votes.aggregate(score=Sum("value"))["score"] or 0
            required_people = task.required_people or 1
            is_ready = task.assigned_to_id and vote_score >= self.REALIZATION_VOTE_THRESHOLD and task.get_team_size() >= required_people
            target_phase = self.Phase.REALIZATION if is_ready else self.Phase.PROPOSAL
            if task.phase == target_phase:
                self.phase = task.phase
                return False

            task.phase = target_phase
            task.save(update_fields=["phase", "updated_at"])
            self.phase = task.phase
            self.updated_at = task.updated_at
            return True

    def can_manage_subtasks(self, user):
        return self.is_user_active_team_member(user)

    def can_user_post(self, user):
        """Return True if the user may write in the task chat room.

        In team mode only the coordinator and approved helpers can post.
        Old tasks (team_mode=False) keep the previous behaviour where every
        group member can write.
        """
        if not user or not user.is_authenticated:
            return False
        if not self.team_mode:
            return True
        return self.is_user_approved(user)

    @classmethod
    def can_user_post_in_chat_room(cls, room, user):
        try:
            task = cls.objects.get(pk=room.source_object_id)
        except cls.DoesNotExist:
            return True
        return task.can_user_post(user)

    def approve_helper(self, user):
        """Coordinator action: add a willing helper to the team."""
        if not self.is_user_helper(user):
            raise ValueError(_("User is not a willing helper for this activity."))
        self.approved_helpers.add(user)

    def remove_helper(self, user):
        """Coordinator action: remove a user from the approved team (not from helpers list)."""
        self.approved_helpers.remove(user)


class TaskVote(models.Model):
    class Value(models.IntegerChoices):
        DOWN = -1, _("Against")
        UP = 1, _("For")

    task = models.ForeignKey(Task, related_name="votes", on_delete=models.CASCADE)
    user = models.ForeignKey(User, related_name="task_votes", on_delete=models.CASCADE)
    value = models.IntegerField(choices=Value.choices)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("task", "user")

    def __str__(self):
        return f"{self.user} -> {self.task} ({self.get_value_display()})"


class TaskSubtask(models.Model):
    task = models.ForeignKey(Task, related_name="subtasks", on_delete=models.CASCADE)
    parent = models.ForeignKey("self", null=True, blank=True, related_name="children", on_delete=models.SET_NULL)
    title = models.CharField(max_length=240)
    is_completed = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("order", "pk")

    def clean(self):
        super().clean()
        if self.parent_id and self.parent.task_id != self.task_id:
            raise ValidationError({"parent": _("A task and its nested tasks must belong to the same activity.")})
        if self.parent_id and self.parent.parent_id:
            raise ValidationError({"parent": _("Tasks can only be nested one level deep.")})

    def __str__(self):
        return self.title


class TaskEvaluation(models.Model):
    class Value(models.TextChoices):
        SUCCESS = "success", _("Success")
        FAILURE = "failure", _("Failure")

    task = models.ForeignKey(Task, related_name="evaluations", on_delete=models.CASCADE)
    user = models.ForeignKey(User, related_name="task_evaluations", on_delete=models.CASCADE)
    value = models.CharField(max_length=16, choices=Value.choices)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("task", "user")

    def __str__(self):
        return f"{self.user} -> {self.task} ({self.get_value_display()})"
