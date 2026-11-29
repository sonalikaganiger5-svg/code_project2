from django.urls import path

from social import views


urlpatterns = [
    path("", views.feed, name="feed"),
    path("media/<path:path>", views.serve_uploaded_media, name="uploaded_media"),
    path("accounts/register/", views.register, name="register"),
    path(
        "accounts/login/",
        views.login_view,
        name="login",
    ),
    path("accounts/logout/", views.logout_view, name="logout"),
    path("people/search/", views.search_people, name="search_people"),
    path("profile/edit/", views.edit_profile, name="edit_profile"),
    path(
        "profile/<str:username>/followers/",
        views.profile_followers,
        name="profile_followers",
    ),
    path(
        "profile/<str:username>/following/",
        views.profile_following,
        name="profile_following",
    ),
    path("profile/<str:username>/", views.profile, name="profile"),
    path("posts/create/", views.create_post, name="create_post"),
    path("posts/<int:post_id>/edit/", views.edit_post, name="edit_post"),
    path("posts/<int:post_id>/delete/", views.delete_post, name="delete_post"),
    path("posts/<int:post_id>/like/", views.toggle_like, name="toggle_like"),
    path("posts/<int:post_id>/comment/", views.add_comment, name="add_comment"),
    path("profile/<str:username>/follow/", views.toggle_follow, name="toggle_follow"),
]
