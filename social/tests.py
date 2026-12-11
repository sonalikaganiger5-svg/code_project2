from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from social.models import Comment, Follow, Like, Post


User = get_user_model()


class SocialFeaturesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(username="alice", password="safe-pass-123")
        cls.bob = User.objects.create_user(username="bob", password="safe-pass-123")
        cls.carol = User.objects.create_user(username="carol", password="safe-pass-123")
        cls.bob.first_name = "Bob"
        cls.bob.last_name = "Builder"
        cls.bob.save(update_fields=["first_name", "last_name"])
        cls.alice_post = Post.objects.create(author=cls.alice, body="Alice update")
        cls.bob_post = Post.objects.create(author=cls.bob, body="Bob update")
        cls.carol_post = Post.objects.create(author=cls.carol, body="Carol update")

    def test_registration_creates_profile_and_signs_user_in(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "new-user",
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "new@example.com",
                "password1": "Complex-pass-124!",
                "password2": "Complex-pass-124!",
            },
        )

        self.assertRedirects(response, reverse("feed"))
        user = User.objects.get(username="new-user")
        self.assertTrue(hasattr(user, "profile"))
        self.assertEqual(user.get_full_name(), "Ada Lovelace")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_feed_shows_own_posts_and_posts_from_followed_users_only(self):
        Follow.objects.create(follower=self.alice, following=self.bob)
        self.client.force_login(self.alice)

        response = self.client.get(reverse("feed"))

        self.assertContains(response, self.alice_post.body)
        self.assertContains(response, self.bob_post.body)
        self.assertNotContains(response, self.carol_post.body)

    def test_post_actions_require_authentication_and_enforce_ownership(self):
        response = self.client.post(
            reverse("delete_post", args=[self.alice_post.pk]),
        )
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('delete_post', args=[self.alice_post.pk])}",
        )
        self.client.force_login(self.bob)
        response = self.client.post(reverse("delete_post", args=[self.alice_post.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Post.objects.filter(pk=self.alice_post.pk).exists())

    def test_signed_in_user_can_create_and_edit_their_own_post(self):
        self.client.force_login(self.alice)

        response = self.client.post(reverse("create_post"), {"body": "  A new thought  "})

        self.assertRedirects(response, reverse("feed"))
        post = Post.objects.get(author=self.alice, body="A new thought")
        response = self.client.post(
            reverse("edit_post", args=[post.pk]),
            {"body": "An updated thought"},
        )
        self.assertRedirects(response, reverse("profile", args=[self.alice.username]))
        post.refresh_from_db()
        self.assertEqual(post.body, "An updated thought")

    def test_signed_in_user_can_create_image_only_post_and_open_its_upload(self):
        image_bytes = BytesIO()
        Image.new("RGB", (4, 4), color="blue").save(image_bytes, format="PNG")
        upload = SimpleUploadedFile(
            "snap.png",
            image_bytes.getvalue(),
            content_type="image/png",
        )
        self.client.force_login(self.alice)

        response = self.client.post(
            reverse("create_post"),
            {"body": "", "image": upload},
        )

        self.assertRedirects(response, reverse("feed"))
        post = Post.objects.filter(author=self.alice).exclude(image="").get()
        self.addCleanup(post.image.delete, save=False)
        self.assertEqual(post.body, "")
        self.assertTrue(post.image.storage.exists(post.image.name))
        self.assertContains(self.client.get(reverse("feed")), post.image.url)

    def test_search_matches_username_first_and_full_name(self):
        for query in ("bob", "Builder", "Bob Builder"):
            with self.subTest(query=query):
                response = self.client.get(reverse("search_people"), {"q": query})
                self.assertContains(response, "@bob")
                self.assertContains(response, "Follow")
        self.assertNotContains(response, "@carol")

    def test_search_shows_a_fallback_when_a_saved_profile_image_is_missing(self):
        self.bob.profile.picture.name = "profile_pictures/missing-qa-image.png"
        self.bob.profile.save(update_fields=["picture"])

        response = self.client.get(reverse("search_people"), {"q": "bob"})

        self.assertContains(response, "data-profile-avatar")
        self.assertContains(response, "data-avatar-fallback")
        self.assertContains(response, "avatar-placeholder")
        self.assertContains(response, ">B</span>")

    def test_user_cannot_edit_another_users_post(self):
        self.client.force_login(self.bob)

        response = self.client.post(
            reverse("edit_post", args=[self.alice_post.pk]),
            {"body": "Changed without permission"},
        )

        self.assertEqual(response.status_code, 403)
        self.alice_post.refresh_from_db()
        self.assertEqual(self.alice_post.body, "Alice update")

    def test_like_is_idempotent_and_toggleable(self):
        self.client.force_login(self.bob)
        url = reverse("toggle_like", args=[self.alice_post.pk])

        self.client.post(url)
        self.client.post(url)
        self.assertFalse(Like.objects.filter(post=self.alice_post, user=self.bob).exists())

        self.client.post(url)
        self.assertTrue(Like.objects.filter(post=self.alice_post, user=self.bob).exists())

    def test_comments_are_saved_with_the_signed_in_author(self):
        self.client.force_login(self.bob)

        response = self.client.post(
            reverse("add_comment", args=[self.alice_post.pk]),
            {"body": "  Nice update!  "},
        )

        self.assertRedirects(response, reverse("feed"))
        comment = Comment.objects.get(post=self.alice_post)
        self.assertEqual(comment.author, self.bob)
        self.assertEqual(comment.body, "Nice update!")

    def test_users_cannot_follow_themselves(self):
        self.client.force_login(self.alice)

        self.client.post(reverse("toggle_follow", args=[self.alice.username]))

        self.assertFalse(
            Follow.objects.filter(follower=self.alice, following=self.alice).exists()
        )

    def test_follow_action_toggles_follow_relationship(self):
        self.client.force_login(self.alice)
        url = reverse("toggle_follow", args=[self.bob.username])

        self.client.post(url)
        self.assertTrue(Follow.objects.filter(follower=self.alice, following=self.bob).exists())
        self.client.post(url)
        self.assertFalse(Follow.objects.filter(follower=self.alice, following=self.bob).exists())

    def test_user_can_update_profile_bio(self):
        self.client.force_login(self.alice)

        response = self.client.post(reverse("edit_profile"), {"bio": "Hello, friends!"})

        self.assertRedirects(response, reverse("profile", args=[self.alice.username]))
        self.alice.profile.refresh_from_db()
        self.assertEqual(self.alice.profile.bio, "Hello, friends!")

    def test_profile_picture_upload_is_saved_and_served(self):
        image_bytes = BytesIO()
        Image.new("RGB", (4, 4), color="green").save(image_bytes, format="PNG")
        upload = SimpleUploadedFile(
            "profile.png",
            image_bytes.getvalue(),
            content_type="image/png",
        )
        self.client.force_login(self.alice)

        response = self.client.post(
            reverse("edit_profile"),
            {"bio": "Here I am", "picture": upload},
        )

        self.assertRedirects(response, reverse("profile", args=["alice"]))
        self.alice.profile.refresh_from_db()
        self.addCleanup(self.alice.profile.picture.delete, save=False)
        self.assertContains(
            self.client.get(reverse("profile", args=["alice"])),
            self.alice.profile.picture.url,
        )
        image_response = self.client.get(self.alice.profile.picture.url)
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(image_response["Content-Type"], "image/png")
        try:
            image_data = b"".join(image_response.streaming_content)
            self.assertEqual(image_data[:8], b"\x89PNG\r\n\x1a\n")
        finally:
            image_response.close()

    def test_profile_connection_counts_link_to_correct_people(self):
        Follow.objects.create(follower=self.alice, following=self.bob)
        Follow.objects.create(follower=self.carol, following=self.alice)

        profile_response = self.client.get(reverse("profile", args=["alice"]))
        self.assertContains(
            profile_response,
            reverse("profile_followers", args=["alice"]),
        )
        self.assertContains(
            profile_response,
            reverse("profile_following", args=["alice"]),
        )

        followers_response = self.client.get(
            reverse("profile_followers", args=["alice"])
        )
        self.assertContains(followers_response, "@carol")
        self.assertNotContains(followers_response, "@bob")

        following_response = self.client.get(
            reverse("profile_following", args=["alice"])
        )
        self.assertContains(following_response, "@bob")
        self.assertNotContains(following_response, "@carol")

    def test_login_rejects_external_redirect_destination(self):
        response = self.client.post(
            f"{reverse('login')}?next=https://example.com/",
            {"username": "alice", "password": "safe-pass-123"},
        )

        self.assertRedirects(response, reverse("feed"))

    def test_empty_post_is_rejected_with_a_helpful_message(self):
        self.client.force_login(self.alice)

        response = self.client.post(reverse("create_post"), {"body": "   "})

        self.assertRedirects(response, reverse("feed"))
        self.assertFalse(Post.objects.filter(author=self.alice, body="").exists())
        self.assertIn(
            "Add some text or choose an image for your post.",
            [str(message) for message in response.wsgi_request._messages],
        )

