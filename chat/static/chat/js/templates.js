/**
 * @file
 * EJS template definitions for chat UI components.
 * Contains template literals for room layout, message display, and history modal.
 * Templates are compiled using EJS (Embedded JavaScript Templates).
 */

import { _ } from './utility.js';

const openRelatedContentLabel = _('Open related content');

/**
 * Room template - main chat room layout
 * Contains message container, image preview, and input controls
 * @type {string}
 */
const room_template = `
<div id='room'>

  <div class="tw-chat-breadcrumb-row">
    <div class="tw-chat-breadcrumb" id="chat-breadcrumb" role="button" tabindex="0" aria-label="${_("Show room list")}" aria-expanded="false" aria-controls="room-list"></div>
    <div class="tw-chat-sort-toolbar" id="chat-sort-toolbar" data-responsive-controls role="toolbar" aria-label="${_("Sorting and filter")}">
      <button type="button" class="tw-sort-btn tw-sort-btn--off" id="chat-sort-likes" data-sort="likes" data-order="none" data-sort-state="none" aria-pressed="false" aria-label="${_("Likes")}" title="${_("Likes")}">
        <i class="fas fa-thumbs-up fa-fw" aria-hidden="true"></i>
        <i class="fas fa-sort tw-sort-arrow tw-sort-arrow--off" aria-hidden="true"></i>
      </button>
    </div>
    <% if (source_url) { %>
      <a class="tw-btn tw-btn-secondary tw-btn-sm tw-min-w-0" href="<%= source_url %>" title="${openRelatedContentLabel}" aria-label="${openRelatedContentLabel}">
        <i class="fas fa-external-link-alt fa-fw tw-flex-shrink-0" aria-hidden="true"></i>
        <span class="tw-min-w-0 tw-truncate">${openRelatedContentLabel}</span>
      </a>
    <% } %>
  </div>

  <div class='tw-chat-messages'>
    <div class='tw-empty-chat-message'>
      ${_("This room is empty, be the first one to write something.")}
    </div>
  </div>

  <div class='tw-image-preview-container tw-d-none'>
    <div class='tw-preview-images'></div>
    <div class='tw-delete-images-preview'>
      <i class='fas fa-times'></i>
    </div>
  </div>

  <div class='tw-chat-controls'>
    <div class="tw-reply-preview tw-d-none" id="reply-preview">
      <span class="tw-reply-preview-label">↩ </span>
      <span class="tw-reply-preview-text" id="reply-preview-text"></span>
      <button class="tw-reply-preview-close" id="reply-preview-close" type="button" title="Anuluj odpowiedź">✕</button>
    </div>
    <div class="tw-compose-box">
      <!-- Rich text input -->
      <div id="message-input" class="tw-message-input-rich" contenteditable="true"
           role="textbox" aria-multiline="true" aria-label="${_("Reply to the appropriate message...")}"
           data-placeholder="${_("Reply to the appropriate message...")}"
           data-hint="${_("Enter send · Shift/Ctrl+Enter new line · Ctrl+B bold · Ctrl+I italic")}"></div>

      <!-- Bottom bar: tools left, counter+send right -->
      <div class="tw-compose-bar">
        <div class="tw-compose-bar-left">
          <!-- Image upload button -->
          <input type='file' id='file-input' class='tw-file-input' multiple='multiple'/>
          <label class='tw-fmt-btn' for='file-input' title='${_("Attach image")}'>
            <i class='fas fa-image'></i>
          </label>

          <div class="tw-compose-separator"></div>

          <div class="tw-fmt-toolbar" id="fmt-toolbar">
            <button class="tw-fmt-btn" data-cmd="bold"      title="Ctrl+B"><b>B</b></button>
            <button class="tw-fmt-btn" data-cmd="italic"    title="Ctrl+I"><i>I</i></button>
            <button class="tw-fmt-btn" data-cmd="underline" title="Ctrl+U"><u>U</u></button>
          </div>

          <!-- Anonymous toggle button -->
          <% if (is_public) { %>
            <div class="tw-compose-separator"></div>
            <button class='tw-fmt-btn tw-anonymous-toggle' id='anonymous-toggle' type='button' title='${_("Anonymous")}'>
              <i class='fas fa-user-secret'></i>
            </button>
          <% } %>
        </div>

        <div class="tw-compose-bar-right">
          <div class="tw-msg-counter" id="msg-counter">
            <span id="msg-counter-val"><%- messageMaxLength %></span> / <%- messageMaxLength %>
          </div>
          <button class='tw-send-message tw-btn tw-btn-primary tw-compose-send'>
            <i class='fas fa-paper-plane'></i>
          </button>
        </div>
      </div>
    </div>
  </div>
</div>
`;

/**
 * Message template - individual message display
 * Shows username, timestamp, content, attachments, and voting controls
 * @type {string}
 */
const message_template = `
<div class='tw-chat-message <% if (own) { %> tw-chat-message--own <% } %><% if (typeof unread_on_entry !== 'undefined' && unread_on_entry) { %> tw-chat-message--unread-on-entry <% } %>' data-message-id="<%-message_id%>" data-room-id="<%-room_id%>">
  <div class='tw-chat-message-content'>

    <div class='tw-msg-body'>
      <% if (reply_to) { %>
      <div class="tw-msg-quote" data-reply-id="<%-reply_to.id%>" data-target-id="<%-reply_to.id%>" role="button" title="Przejdź do oryginału">
        <span class="tw-msg-quote-mark">"</span>
        <span class="tw-msg-quote-author">@<%- reply_to.display_name || reply_to.username %>:</span>
        <span class="tw-msg-quote-text"><%-reply_to.text_snippet%></span>
        <span class="tw-msg-quote-mark">"</span>
        <button class="tw-msg-quote-jump" data-target-id="<%-reply_to.id%>" type="button" title="Przejdź do oryginału">↗</button>
      </div>
      <% } %>
      <div class='tw-attachment-image-container'>
        <% if (attachments && attachments.images) { %>
          <% for (let filename of attachments.images) { %>
            <img class='tw-attached-image' loading='<%- typeof eager_images !== "undefined" && eager_images ? "eager" : "lazy" %>' src='/media/uploads/<%- encodeURIComponent(filename).replace(/'/g, '%27') %>'>
          <% } %>
        <% } %>
      </div>
      <div class='tw-msg-text' data-raw="<%=raw_message%>"><%-message%></div>
    </div>

    <div class='tw-chat-message-header'>
      <div class='tw-chat-message-header-left'>
        <% const _hasProfileLink = (typeof user_id !== 'undefined' && user_id); %>
        <% if (_hasProfileLink) { %><a class='tw-username tw-username-link' href='/obywatele/<%- user_id %>/'><% } else { %><span class='tw-username'><% } %>
          <span class='tw-avatar-presence'>
            <% if (typeof avatar_url !== 'undefined' && avatar_url) { %>
              <img class='tw-avatar tw-avatar-2xl' src='<%- avatar_url %>' alt=''>
            <% } else { %>
              <span class='tw-avatar tw-avatar-2xl tw-avatar-fallback<% if (typeof citizen_color_class !== "undefined" && citizen_color_class) { %> <%- citizen_color_class %><% } %>'><%= (typeof initials !== 'undefined' && initials) ? initials : (username || '').slice(0, 2).toUpperCase() %></span>
            <% } %>
            <span class='tw-presence-dot tw-presence-<%- typeof presence_status !== "undefined" ? presence_status : "red" %>' data-presence-user-id='<%- typeof user_id !== "undefined" ? user_id : "" %>' data-presence-status='<%- typeof presence_status !== "undefined" ? presence_status : "red" %>' data-presence-source='<%- typeof presence_source !== "undefined" ? presence_source : "" %>' data-presence-timestamp='<%- typeof presence_timestamp !== "undefined" ? presence_timestamp : "" %>' data-presence-green-minutes='<%- typeof window !== "undefined" && window.WK_PRESENCE_GREEN_MINUTES || 15 %>' data-presence-yellow-days='<%- typeof window !== "undefined" && window.WK_PRESENCE_YELLOW_DAYS || 7 %>'></span>
          </span><span class='tw-username-name'><%= (typeof display_name !== 'undefined' && display_name) ? display_name : (username || '') %></span>
        <% if (_hasProfileLink) { %></a><% } else { %></span><% } %>
      </div>
      <div class='tw-chat-message-header-right'>
        <span class='tw-message-timestamp' data-message-id='<%-message_id%>'><%- latest_ts %></span>
        <button type='button' class='tw-btn tw-btn-sm tw-message-btn tw-show-history <% if (!edited) { %>tw-d-none<% } %>'
          data-message-id='<%-message_id%>'
          title='${_("edited")}'>
          <i class='fas fa-history'></i>
        </button>
        <% if (own) { %>
          <button type='button' class='tw-btn tw-btn-sm tw-message-btn tw-edit-message' data-message-id="<%-message_id%>"
            title='${_("edit")}'>
            <i class='fas fa-pen'></i>
          </button>
        <% } %>
        <button type='button'
          class='tw-btn tw-btn-sm tw-message-btn tw-reply-btn'
          data-message-id='<%-message_id%>'
          data-username='<%= (typeof display_name !== "undefined" && display_name) ? display_name : (username || "") %>'
          data-snippet='<%-raw_message.replace(/<[^>]*>/g,"").slice(0,320)%>'
          title='Odpowiedz'>
          <i class='fas fa-reply'></i>
        </button>
        <button type='button'
          class='tw-btn tw-btn-sm tw-message-btn tw-copy-message-url'
          data-room-id='<%-room_id%>'
          data-message-id='<%-message_id%>'
          title='${_("Copy link")}'>
          <i class='fas fa-link'></i>
        </button>
        <% const _isBookmarked = typeof is_bookmarked !== 'undefined' && is_bookmarked; %>
        <% const _bookmarkTitle = _isBookmarked ? ${JSON.stringify(_("Remove bookmark"))} : ${JSON.stringify(_("Add bookmark"))}; %>
        <button type='button'
          class='tw-btn tw-btn-sm tw-message-btn tw-bookmark-message'
          data-message-id='<%-message_id%>'
          data-is-bookmarked='<%- _isBookmarked %>'
          aria-pressed='<%- _isBookmarked %>'
          aria-label='<%- _bookmarkTitle %>'
          title='<%- _bookmarkTitle %>'
          <% if (!/^\\d+$/.test(String(message_id))) { %>disabled<% } %>>
          <i class='<%- _isBookmarked ? "fas" : "far" %> fa-star'></i>
        </button>
      </div>
    </div>

    <%
      const _totalVotes = upvotes + downvotes;
      const _pct = _totalVotes > 0 ? Math.round((upvotes / _totalVotes) * 100) : 0;
      const _barCls = _pct >= 60 ? 'tw-vote-bar--positive' : (_pct >= 40 ? 'tw-vote-bar--neutral' : 'tw-vote-bar--negative');
    %>
    <div class="tw-msg-meta-row">
      <% const _reactionOptions = [
        ['solid_reasoning','brain','${_('Solid reasoning')}','${_('Reasoning is coherent and supported by arguments.')}'],
        ['changes_opinion','arrows-rotate','${_('Changes my view')}','${_('This argument makes me reconsider my view.')}'],
        ['logical_fallacy','triangle-exclamation','${_('Logical fallacy')}','${_('Contains a logical error or fallacy.')}'],
        ['missing_evidence','magnifying-glass','${_('Missing evidence')}','${_('Claim is unsupported or selectively presented.')}'],
        ['emotional_manipulation','heart-crack','${_('Emotional manipulation')}','${_('Appeals to emotion instead of arguments.')}'],
        ['strawman','mask','${_('Strawman')}','${_('Replaces the original argument with an easier one to attack.')}'],
        ['one_sided','scale-unbalanced','${_('One-sided')}','${_('Omits important context.')}']
      ]; %>
      <div class="tw-flex tw-items-center tw-gap-1 tw-w-full" data-votes-read-row>
        <div class="tw-flex tw-items-center tw-gap-1 tw-flex-1 tw-min-w-0">
          <% if (type == "public") { %>
            <button type='button' data-event-name='upvote' data-message-id="<%-message_id%>" class='tw-btn tw-btn-sm tw-message-btn tw-msg-vote' title='${_("Upvote")}<% if (typeof upvoters !== "undefined" && upvoters && upvoters.length) { %>: <%= upvoters.join(", ") %><% } %>'>
              <i class='fas fa-thumbs-up'></i>
              <span class='tw-msg-upvotes'><%-upvotes%></span>
            </button>
            <button type='button' data-event-name='downvote' data-message-id="<%-message_id%>" class='tw-btn tw-btn-sm tw-message-btn tw-msg-vote' title='${_("Downvote")}<% if (typeof downvoters !== "undefined" && downvoters && downvoters.length) { %>: <%= downvoters.join(", ") %><% } %>'>
              <i class='fas fa-thumbs-down'></i>
              <span class='tw-msg-downvotes'><%-downvotes%></span>
            </button>
          <% } %>

          <% if (_totalVotes >= 3) { %>
            <div class="tw-vote-bar-wrap">
              <div class="tw-vote-bar-fill <%- _barCls %>" style="--vote-progress:<%- _pct %>%"></div>
            </div>
            <span class="tw-vote-bar-label"><%- _pct %>% popiera</span>
          <% } %>
        </div>

        <button type="button" class="tw-reaction-btn tw-read-by-toggle tw-ms-auto" data-message-id="<%- message_id %>" title="<%- (read_by && read_by.length) ? read_by.length + ' osób przeczytało tę wiadomość' : 'Nikt jeszcze nie przeczytał' %>">
          <i class="fas fa-eye"></i>
          <% if (read_by && read_by.length) { %><span class="tw-read-by-count"><%- read_by.length %></span><% } %>
        </button>
        <div class="tw-read-by-dropdown tw-d-none" id="read-by-dropdown-<%- message_id %>">
          <div class="tw-read-by-list">
            <% if (read_by && read_by.length) { %>
              <% for (const _u of read_by) { %>
                <div class="tw-read-by-item">
                  <span class="tw-avatar-presence">
                    <% if (_u.avatar_url) { %>
                      <img class="tw-avatar tw-avatar-xl" src="<%- _u.avatar_url %>" alt="<%- _u.display_name || _u.username %>">
                    <% } else { %>
                      <span class="tw-avatar tw-avatar-xl tw-avatar-fallback<% if (_u.citizen_color_class) { %> <%- _u.citizen_color_class %><% } %>"><%= _u.initials || (_u.username || '').slice(0, 2).toUpperCase() %></span>
                    <% } %>
                    <span class="tw-presence-dot tw-presence-<%- _u.presence_status || 'red' %>" data-presence-user-id="<%- _u.user_id %>" data-presence-status="<%- _u.presence_status || 'red' %>" data-presence-source="<%- _u.presence_source || '' %>" data-presence-timestamp="<%- _u.presence_timestamp || '' %>" data-presence-green-minutes="<%- window.WK_PRESENCE_GREEN_MINUTES %>" data-presence-yellow-days="<%- window.WK_PRESENCE_YELLOW_DAYS %>"></span>
                  </span>
                  <span class="tw-read-by-username"><%- _u.display_name || _u.username %></span>
                </div>
              <% } %>
            <% } else { %>
              <div class="tw-read-by-item tw-read-by-empty">Nikt jeszcze nie przeczytał</div>
            <% } %>
          </div>
        </div>
      </div>

      <div class="tw-flex tw-flex-wrap tw-items-center tw-justify-end tw-gap-1 tw-w-full" data-reaction-controls>
        <div class="tw-flex tw-flex-wrap tw-items-center tw-justify-end tw-gap-1 tw-max-w-full" data-reaction-summary>
          <% for (const [_key, _icon, _label, _description] of _reactionOptions) { %>
            <% if ((reactions[_key] || 0) > 0) { %>
              <% if (own) { %>
                <span class="tw-reaction-btn tw-reaction-btn--readonly<% if ((your_reactions||[]).includes(_key)) { %> tw-reaction-btn--active<% } %>"
                      data-reaction="<%- _key %>" aria-disabled="true"
                      aria-label="<%- _label %>: <%- reactions[_key] %>"
                      title="<%- _label %> — <%- _description %>">
                  <i class="fas fa-<%- _icon %> fa-fw" aria-hidden="true"></i>
                  <span class="tw-reaction-count"><%- reactions[_key] %></span>
                </span>
              <% } else { %>
                <button class="tw-reaction-btn<% if ((your_reactions||[]).includes(_key)) { %> tw-reaction-btn--active<% } %>"
                        data-reaction="<%- _key %>" data-message-id="<%- message_id %>"
                        type="button" aria-pressed="<%- (your_reactions||[]).includes(_key) %>"
                        aria-label="<%- _label %>: <%- reactions[_key] %>"
                        title="<%- _label %> — <%- _description %>">
                  <i class="fas fa-<%- _icon %> fa-fw" aria-hidden="true"></i>
                  <span class="tw-reaction-count"><%- reactions[_key] %></span>
                </button>
              <% } %>
            <% } %>
          <% } %>
        </div>

        <div class="tw-dropdown<% if (own) { %> tw-d-none<% } %>">
          <button class="tw-btn tw-btn-secondary tw-btn-sm" type="button"
                  data-tw-toggle="dropdown" aria-expanded="false"
                  data-tw-dropdown-fixed
                  data-tw-dropdown-auto-flip
                  aria-controls="message-reactions-<%- message_id %>"
                  aria-label="${_('Reactions')}" title="${_('Reactions')}">
            <i class="fas fa-comment-dots" aria-hidden="true"></i>
            <span data-reaction-label>${_('Reactions')}</span>
            <i class="fas fa-chevron-down" aria-hidden="true"></i>
          </button>
          <div class="tw-dropdown-menu tw-dropdown-menu-end tw-dropdown-menu--viewport-fit tw-w-80 tw-max-w-[calc(100vw-2rem)] tw-max-h-72 tw-overflow-y-auto"
               id="message-reactions-<%- message_id %>">
            <% for (const [_key, _icon, _label, _description] of _reactionOptions) { %>
              <button class="tw-dropdown-item tw-reaction-btn tw-flex tw-items-start tw-gap-2<% if ((your_reactions||[]).includes(_key)) { %> tw-reaction-btn--active<% } %>"
                      data-reaction="<%- _key %>" data-message-id="<%- message_id %>"
                      type="button" aria-pressed="<%- (your_reactions||[]).includes(_key) %>"
                      title="<%- _description %>">
                <i class="fas fa-<%- _icon %> fa-fw tw-mt-1" aria-hidden="true"></i>
                <span class="tw-flex-1 tw-text-start">
                  <span class="tw-block"><%- _label %></span>
                  <span class="tw-block tw-text-xs tw-text-muted"><%- _description %></span>
                </span>
                <span class="tw-reaction-count"><%- reactions[_key] || 0 %></span>
              </button>
            <% } %>
          </div>
        </div>
      </div>
    </div>

  </div>
</div>
`;

/**
 * Message history template - table showing edit history
 * Displays timestamped table of message edits
 * @type {string}
 */
const history_template = `
<table class='tw-chat-history-table tw-w-full'>
<% for (let [i, entry] of Object.entries(history)) { %>
  <tr>
    <td class='tw-chat-history-index'><%- parseInt(i) + 1 %>.</td>
    <td> <%- entry.text %> </td>
    <td class='tw-chat-history-meta'>
      <%- entry.formattedTime %>
    </td>
  </tr>
<% } %>
</table>
`;

/**
 * Compiles room template into a render function
 * @returns {Function} - EJS template function
 */
export const Room = ejs.compile(room_template);

/**
 * Compiles message template into a render function
 * @returns {Function} - EJS template function
 */
export const Message = ejs.compile(message_template);

/**
 * Compiles history template into a render function
 * @returns {Function} - EJS template function
 */
export const MessageHistory = ejs.compile(history_template);