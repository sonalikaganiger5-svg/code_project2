from django.contrib import admin

from social.models import Comment, Follow, Like, Post, Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "bio")
    search_fields = ("user__username", "bio")


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("author", "created_at", "body")
    list_filter = ("created_at",)
    search_fields = ("author__username", "body")


admin.site.register(Comment)
admin.site.register(Like)
admin.site.register(Follow)
