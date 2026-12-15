import mimetypes

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied, SuspiciousFileOperation
from django.core.files.storage import default_storage
from django.db.models import CharField, Count, Exists, OuterRef, Q, Value
from django.db.models.functions import Concat
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from social.forms import CommentForm, PostForm, ProfileForm, RegistrationForm
from social.models import Comment, Follow, Like, Post, Profile


def _safe_next(request, fallback="feed"):
    candidate = request.POST.get("next") or request.GET.get("next")
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback


def register(request):
    if request.user.is_authenticated:
        return redirect("feed")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome! Your account is ready.")
        return redirect("feed")
    return render(request, "registration/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("feed")
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect(_safe_next(request))
    return render(request, "registration/login.html", {"form": form})


@require_POST
@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("login")


@login_required
def feed(request):
    followed_users = Follow.objects.filter(follower=request.user).values("following_id")
    posts = (
        Post.objects.filter(Q(author=request.user) | Q(author_id__in=followed_users))
        .select_related("author", "author__profile")
        .prefetch_related("comments__author__profile")
        .annotate(
            like_count=Count("likes", distinct=True),
            comment_count=Count("comments", distinct=True),
            liked_by_user=Exists(
                Like.objects.filter(post=OuterRef("pk"), user=request.user)
            ),
        )
    )
    return render(
        request,
        "social/feed.html",
        {"posts": posts, "post_form": PostForm(), "comment_form": CommentForm()},
    )


def search_people(request):
    query = request.GET.get("q", "").strip()
    User = get_user_model()
    users = User.objects.none()
    if query:
        users = (
            User.objects.annotate(
                full_name=Concat(
                    "first_name",
                    Value(" "),
                    "last_name",
                    output_field=CharField(),
                )
            )
            .filter(
                Q(username__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(full_name__icontains=query)
            )
            .select_related("profile")
            .annotate(
                is_following=Exists(
                    Follow.objects.filter(
                        follower=request.user
                        if request.user.is_authenticated
                        else None,
                        following=OuterRef("pk"),
                    )
                )
            )
            .order_by("username")[:40]
        )
    return render(
        request,
        "social/search_results.html",
        {"query": query, "people": users},
    )


def profile(request, username):
    user = get_object_or_404(get_user_model(), username=username)
    posts = (
        Post.objects.filter(author=user)
        .select_related("author", "author__profile")
        .prefetch_related("comments__author__profile")
        .annotate(
            like_count=Count("likes", distinct=True),
            comment_count=Count("comments", distinct=True),
            liked_by_user=Exists(
                Like.objects.filter(
                    post=OuterRef("pk"),
                    user=request.user if request.user.is_authenticated else None,
                )
            ),
        )
    )
    following = (
        request.user.is_authenticated
        and Follow.objects.filter(follower=request.user, following=user).exists()
    )
    return render(
        request,
        "social/profile.html",
        {
            "profile_user": user,
            "posts": posts,
            "post_form": PostForm(),
            "comment_form": CommentForm(),
            "is_following": following,
            "follower_count": user.followers.count(),
            "following_count": user.following.count(),
        },
    )


def profile_followers(request, username):
    profile_user = get_object_or_404(get_user_model(), username=username)
    people = (
        get_user_model()
        .objects.filter(following__following=profile_user)
        .select_related("profile")
        .order_by("username")
    )
    return render(
        request,
        "social/connections.html",
        {
            "profile_user": profile_user,
            "people": people,
            "connection_title": f"Followers of {profile_user.username}",
            "empty_message": "No followers yet.",
        },
    )


def profile_following(request, username):
    profile_user = get_object_or_404(get_user_model(), username=username)
    people = (
        get_user_model()
        .objects.filter(followers__follower=profile_user)
        .select_related("profile")
        .order_by("username")
    )
    return render(
        request,
        "social/connections.html",
        {
            "profile_user": profile_user,
            "people": people,
            "connection_title": f"People followed by {profile_user.username}",
            "empty_message": "Not following anyone yet.",
        },
    )


@require_GET
def serve_uploaded_media(request, path):
    try:
        uploaded_file = default_storage.open(path, "rb")
    except (FileNotFoundError, SuspiciousFileOperation):
        raise Http404 from None

    content_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return FileResponse(uploaded_file, content_type=content_type)


@login_required
def edit_profile(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    form = ProfileForm(
        request.POST or None,
        request.FILES or None,
        instance=profile,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile has been updated.")
        return redirect("profile", username=request.user.username)
    return render(request, "social/edit_profile.html", {"form": form})


@require_POST
@login_required
def create_post(request):
    form = PostForm(request.POST, request.FILES)
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        messages.success(request, "Your post has been published.")
    else:
        messages.error(
            request,
            "; ".join(error for errors in form.errors.values() for error in errors),
        )
    return redirect(_safe_next(request))


@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.id:
        raise PermissionDenied
    form = PostForm(
        request.POST or None,
        request.FILES or None,
        instance=post,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your post has been updated.")
        return redirect("profile", username=request.user.username)
    return render(request, "social/post_form.html", {"form": form, "post": post})


@require_POST
@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.id:
        raise PermissionDenied
    post.delete()
    messages.success(request, "Your post has been deleted.")
    return redirect(_safe_next(request))


@require_POST
@login_required
def toggle_like(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    like, created = Like.objects.get_or_create(post=post, user=request.user)
    if not created:
        like.delete()
    return redirect(_safe_next(request))


@require_POST
@login_required
def add_comment(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.user
        comment.save()
        messages.success(request, "Your comment has been added.")
    else:
        messages.error(
            request,
            "; ".join(error for errors in form.errors.values() for error in errors),
        )
    return redirect(_safe_next(request))


@require_POST
@login_required
def toggle_follow(request, username):
    user = get_object_or_404(get_user_model(), username=username)
    if user == request.user:
        messages.error(request, "You can't follow yourself.")
    else:
        follow, created = Follow.objects.get_or_create(
            follower=request.user,
            following=user,
        )
        if not created:
            follow.delete()
    return redirect(_safe_next(request, fallback=f"/profile/{username}/"))
