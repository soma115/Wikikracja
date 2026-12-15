from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction as db_transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.generic import View

from ..forms import PaymentPlanForm, TransactionForm
from ..models import PaymentDue, PaymentPlan, Transaction
from ..services import cancel_payment_due, confirm_payment_due, delete_payment_plan, ensure_next_payment_periods, update_next_payment_period
from .base import BookkeepingDetailView, BookkeepingListView


class PaymentPlanListView(BookkeepingListView):
    model = PaymentPlan
    template_name = 'bookkeeping/payment_plan_list.html'
    context_object_name = 'payment_plans'

    def get_queryset(self):
        return PaymentPlan.objects.select_related('entity', 'category', 'partner', 'author', 'treasurer').order_by('-is_active', 'first_due_date', 'name', 'pk')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_plan_count'] = PaymentPlan.objects.filter(is_active=True).count()
        context['cta_url'] = reverse('bookkeeping:payment_plan_create')
        context['cta_label'] = _('Add recurring payment')
        context['cta_icon'] = 'plus'
        context['cta_end'] = True
        return context


class PaymentPlanDetailView(BookkeepingDetailView):
    model = PaymentPlan
    template_name = 'bookkeeping/payment_plan_detail.html'
    context_object_name = 'payment_plan'

    def get_queryset(self):
        return PaymentPlan.objects.select_related('entity', 'category', 'partner', 'author', 'treasurer')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['payment_dues'] = self.object.dues.select_related('debtor', 'debtor_partner', 'entity', 'payment_transaction').order_by('-due_date', '-pk')[:12]
        context['payment_plans_url'] = reverse('bookkeeping:payment_plan_list')
        return context


class PaymentDueDetailView(BookkeepingDetailView):
    model = PaymentDue
    template_name = 'bookkeeping/payment_due_detail.html'
    context_object_name = 'payment_due'

    def get_queryset(self):
        return PaymentDue.objects.select_related('plan', 'entity', 'category', 'partner', 'debtor', 'debtor_partner', 'treasurer', 'cancelled_by', 'payment_transaction', 'payment_transaction__author')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['payment_plan_url'] = reverse('bookkeeping:payment_plan_detail', kwargs={'pk': self.object.plan_id})
        return context


class PaymentPlanCreateView(LoginRequiredMixin, View):
    template_name = 'bookkeeping/payment_plan_form.html'

    def get(self, request):
        form = PaymentPlanForm()
        return render(request, self.template_name, {'form': form})

    def post(self, request):
        form = PaymentPlanForm(request.POST)
        if form.is_valid():
            with db_transaction.atomic():
                plan = form.save(commit=False)
                plan.author = request.user
                plan.next_due_date = plan.first_due_date
                plan.save()
                form.save_m2m()
                ensure_next_payment_periods(plan.pk)
            messages.success(request, _('Payment plan created.'))
            return redirect('bookkeeping:payment_plan_list')
        return render(request, self.template_name, {'form': form})


class PaymentPlanUpdateView(LoginRequiredMixin, View):
    template_name = 'bookkeeping/payment_plan_form.html'

    def get(self, request, pk):
        plan = get_object_or_404(PaymentPlan, pk=pk)
        return render(request, self.template_name, {'form': PaymentPlanForm(instance=plan), 'plan': plan})

    def post(self, request, pk):
        plan = get_object_or_404(PaymentPlan, pk=pk)
        form = PaymentPlanForm(request.POST, instance=plan)
        if form.is_valid():
            with db_transaction.atomic():
                plan = form.save()
                update_next_payment_period(plan)
                if plan.is_active:
                    ensure_next_payment_periods(plan.pk)
            messages.success(request, _('Payment plan saved.'))
            return redirect('bookkeeping:payment_plan_list')
        return render(request, self.template_name, {'form': form, 'plan': plan})


class PaymentPlanEndView(LoginRequiredMixin, View):
    def post(self, request, pk):
        PaymentPlan.objects.filter(pk=pk, is_active=True).update(is_active=False, next_due_date=None, updated_at=timezone.now())
        messages.success(request, _('Payment plan ended. Existing payment dues were preserved.'))
        return redirect('bookkeeping:payment_plan_list')


class PaymentPlanDeleteView(LoginRequiredMixin, View):
    template_name = 'bookkeeping/payment_plan_confirm_delete.html'

    def get(self, request, pk):
        plan = get_object_or_404(PaymentPlan, pk=pk)
        dues = plan.dues.all()
        return render(
            request,
            self.template_name,
            {
                'object': plan,
                'cancel_url': reverse('bookkeeping:payment_plan_detail', kwargs={'pk': plan.pk}),
                'unpaid_due_count': dues.exclude(payment_transaction__status=Transaction.Status.POSTED).count(),
                'preserved_transaction_count': dues.filter(payment_transaction__status=Transaction.Status.POSTED).count(),
            },
        )

    def post(self, request, pk):
        try:
            delete_payment_plan(pk)
        except PaymentPlan.DoesNotExist as error:
            raise Http404 from error
        messages.success(request, _('Payment plan deleted. Paid transactions were preserved without the plan.'))
        return redirect('bookkeeping:payment_plan_list')


class PaymentDueConfirmView(LoginRequiredMixin, View):
    template_name = 'bookkeeping/payment_due_confirm.html'

    def _get_due(self, pk):
        return get_object_or_404(PaymentDue.objects.select_related('plan', 'entity', 'category', 'partner', 'payment_transaction'), pk=pk)

    def _transaction_form(self, due, data=None):
        initial = {'type': due.direction, 'entity': due.entity_id, 'partner': due.partner_id, 'category': due.category_id, 'amount': due.amount, 'payment_received_date': timezone.localdate(), 'note': due.name}
        form = TransactionForm(data, initial=initial)
        form.fields['type'].disabled = True
        return form

    def get(self, request, pk):
        due = self._get_due(pk)
        if due.is_paid:
            return redirect('bookkeeping:transaction_detail', pk=due.transaction.pk)
        if due.cancelled_at:
            return redirect('bookkeeping:payment_due_detail', pk=due.pk)
        return render(request, self.template_name, {'payment_due': due, 'transaction_form': self._transaction_form(due)})

    def post(self, request, pk):
        due = self._get_due(pk)
        if due.is_paid:
            return redirect('bookkeeping:transaction_detail', pk=due.transaction.pk)
        if due.cancelled_at:
            return redirect('bookkeeping:payment_due_detail', pk=due.pk)
        form = self._transaction_form(due, request.POST)
        if form.is_valid():
            try:
                transaction, created = confirm_payment_due(due.pk, form.cleaned_data, request.user)
            except ValidationError as error:
                form.add_error(None, error)
            else:
                if created:
                    messages.success(request, _('Payment confirmed and transaction recorded.'))
                return redirect('bookkeeping:transaction_detail', pk=transaction.pk)
        return render(request, self.template_name, {'payment_due': due, 'transaction_form': form})


class PaymentDueCancelView(LoginRequiredMixin, View):
    def post(self, request, pk):
        try:
            cancel_payment_due(pk, request.user)
        except ValidationError as error:
            messages.error(request, error)
        else:
            messages.success(request, _('Payment due cancelled.'))
        return redirect('bookkeeping:payment_due_detail', pk=pk)
