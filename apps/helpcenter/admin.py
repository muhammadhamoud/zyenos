from django.contrib import admin

from apps.helpcenter.models import ArticleFeedback, ChatWaitlist, HelpArticle, HelpCategory, SupportTicket, TicketMessage


@admin.register(HelpCategory)
class HelpCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'sort_order', 'is_active')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(HelpArticle)
class HelpArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'category', 'is_published', 'is_featured', 'views', 'published_at')
    list_filter = ('kind', 'is_published', 'category')
    search_fields = ('title', 'summary', 'body', 'tags')
    prepopulated_fields = {'slug': ('title',)}


class TicketMessageInline(admin.TabularInline):
    model = TicketMessage
    extra = 0
    fields = ('author', 'body', 'is_internal', 'is_event', 'attachment_name', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ('id', 'subject', 'requester', 'category', 'priority', 'status', 'assignee', 'last_activity_at')
    list_filter = ('status', 'priority', 'category')
    search_fields = ('subject', 'requester__email')
    inlines = [TicketMessageInline]


admin.site.register(ArticleFeedback)
admin.site.register(ChatWaitlist)
