import os
import subprocess
import sys
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from social.models import Comment, Follow, Like, Post


User = get_user_model()


def make_image_upload(name, color):
    image_bytes = BytesIO()
    Image.new("RGB", (4, 4), color=color).save(image_bytes, format="PNG")
    return SimpleUploadedFile(name, image_bytes.getvalue(), content_type="image/png")


class MediaStorageSettingsTests(SimpleTestCase):
    def load_storage_backend(self, debug, cloudinary_url=None):
        environment = os.environ.copy()
        environment["DEBUG"] = "True" if debug else "False"
        environment["SECRET_KEY"] = "settings-test-only-key"
        environment.pop("DATABASE_URL", None)
        if cloudinary_url is None:
            environment.pop("CLOUDINARY_URL", None)
        else:
            environment["CLOUDINARY_URL"] = cloudinary_url

        return subprocess.run(
            [
                sys.executable,
                "-c",
                "import config.settings as settings; "
                "print(settings.STORAGES['default']['BACKEND'])",
            ],
            cwd=Path(__file__).resolve().parent.parent,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_local_development_uses_filesystem_without_cloudinary_credentials(self):
        result = self.load_storage_backend(debug=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.strip(),
            "django.core.files.storage.FileSystemStorage",
        )

    def test_production_uses_cloudinary_when_environment_value_is_valid(self):
        result = self.load_storage_backend(
            debug=False,
            cloudinary_url="CLOUDINARY_URL=cloudinary://123456789:secret@sample-cloud",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.strip(),
            "cloudinary_storage.storage.MediaCloudinaryStorage",
        )

    def test_production_uses_filesystem_storage_without_valid_cloudinary_url(self):
        for cloudinary_url in (None, "not-a-cloudinary-url"):
            with self.subTest(cloudinary_url=cloudinary_url):
                result = self.load_storage_backend(
                    debug=False,
                    cloudinary_url=cloudinary_url,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    result.stdout.strip(),
                    "django.core.files.storage.FileSystemStorage",
                )

    def test_production_collectstatic_command_is_available_without_cloudinary(self):
        environment = os.environ.copy()
        environment["DEBUG"] = "False"
        environment["SECRET_KEY"] = "settings-test-only-key"
        environment.pop("DATABASE_URL", None)
        environment.pop("CLOUDINARY_URL", None)

        result = subprocess.run(
            [
                sys.executable,
                "manage.py",
                "collectstatic",
                "--dry-run",
                "--no-input",
            ],
            cwd=Path(__file__).resolve().parent.parent,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)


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
        image_response = self.client.get(post.image.url)
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(image_response["Content-Type"], "image/png")
        try:
            image_data = b"".join(image_response.streaming_content)
            self.assertEqual(image_data[:8], b"\x89PNG\r\n\x1a\n")
        finally:
            image_response.close()

    def test_three_users_share_post_and_profile_images_across_sessions(self):
        Follow.objects.create(follower=self.bob, following=self.alice)
        Follow.objects.create(follower=self.carol, following=self.alice)
        Follow.objects.create(follower=self.alice, following=self.bob)
        Follow.objects.create(follower=self.carol, following=self.bob)
        clients = {
            self.alice: Client(),
            self.bob: Client(),
            self.carol: Client(),
        }
        for user, client in clients.items():
            client.force_login(user)

        response = clients[self.alice].post(
            reverse("edit_profile"),
            {"bio": "", "picture": make_image_upload("alice.png", "green")},
        )
        self.assertRedirects(response, reverse("profile", args=["alice"]))
        self.alice.profile.refresh_from_db()
        self.addCleanup(self.alice.profile.picture.delete, save=False)
        alice_picture_url = self.alice.profile.picture.url

        response = clients[self.alice].post(
            reverse("create_post"),
            {
                "body": "Alice's shared photo",
                "image": make_image_upload("alice-post.png", "blue"),
            },
        )
        self.assertRedirects(response, reverse("feed"))
        alice_post = Post.objects.get(author=self.alice, body="Alice's shared photo")
        self.addCleanup(alice_post.image.delete, save=False)
        Comment.objects.create(
            post=alice_post,
            author=self.alice,
            body="A photo comment",
        )

        for user in (self.bob, self.carol):
            with self.subTest(viewer=user.username):
                feed_response = clients[user].get(reverse("feed"))
                self.assertContains(feed_response, alice_post.image.url)
                self.assertContains(feed_response, alice_picture_url, count=3)
                self.assertContains(feed_response, "Photo attached to this post")
                image_response = clients[user].get(alice_post.image.url)
                self.assertEqual(image_response.status_code, 200)
                self.assertEqual(
                    b"".join(image_response.streaming_content)[:8],
                    b"\x89PNG\r\n\x1a\n",
                )
                image_response.close()

                profile_response = clients[user].get(
                    reverse("profile", args=["alice"])
                )
                self.assertContains(profile_response, alice_picture_url)
                self.assertContains(profile_response, alice_post.image.url)
                search_response = clients[user].get(
                    reverse("search_people"),
                    {"q": "alice"},
                )
                self.assertContains(search_response, alice_picture_url)
                following_response = clients[user].get(
                    reverse("profile_following", args=["bob"])
                )
                self.assertContains(following_response, alice_picture_url)

        response = clients[self.bob].post(
            reverse("edit_profile"),
            {"bio": "", "picture": make_image_upload("bob-old.png", "orange")},
        )
        self.assertRedirects(response, reverse("profile", args=["bob"]))
        self.bob.profile.refresh_from_db()
        old_bob_picture = self.bob.profile.picture
        old_bob_picture_url = old_bob_picture.url
        self.addCleanup(old_bob_picture.delete, save=False)
        response = clients[self.bob].post(
            reverse("edit_profile"),
            {"bio": "", "picture": make_image_upload("bob-new.png", "yellow")},
        )
        self.assertRedirects(response, reverse("profile", args=["bob"]))
        self.bob.profile.refresh_from_db()
        self.addCleanup(self.bob.profile.picture.delete, save=False)
        bob_picture_url = self.bob.profile.picture.url
        self.assertNotEqual(bob_picture_url, old_bob_picture_url)

        response = clients[self.bob].post(
            reverse("create_post"),
            {
                "body": "Bob's shared photo",
                "image": make_image_upload("bob-post.png", "red"),
            },
        )
        self.assertRedirects(response, reverse("feed"))
        bob_post = Post.objects.get(author=self.bob, body="Bob's shared photo")
        self.addCleanup(bob_post.image.delete, save=False)

        for user in (self.alice, self.carol):
            with self.subTest(viewer_of_bob=user.username):
                feed_response = clients[user].get(reverse("feed"))
                self.assertContains(feed_response, bob_post.image.url)
                self.assertContains(feed_response, bob_picture_url)
                image_response = clients[user].get(bob_post.image.url)
                self.assertEqual(image_response.status_code, 200)
                self.assertEqual(
                    b"".join(image_response.streaming_content)[:8],
                    b"\x89PNG\r\n\x1a\n",
                )
                image_response.close()
                profile_response = clients[user].get(reverse("profile", args=["bob"]))
                self.assertContains(profile_response, bob_picture_url)
                self.assertNotContains(profile_response, old_bob_picture_url)
                following_response = clients[user].get(
                    reverse("profile_following", args=["alice"])
                )
                self.assertContains(following_response, bob_picture_url)

        for user, client in clients.items():
            with self.subTest(relogin=user.username):
                client.post(reverse("logout"))
                login_response = client.post(
                    reverse("login"),
                    {"username": user.username, "password": "safe-pass-123"},
                )
                self.assertRedirects(login_response, reverse("feed"))
                refreshed_feed = client.get(reverse("feed"))
                self.assertContains(refreshed_feed, alice_post.image.url)
                self.assertContains(refreshed_feed, alice_picture_url)
                self.assertContains(refreshed_feed, bob_post.image.url)
                self.assertContains(refreshed_feed, bob_picture_url)

    def test_legacy_local_images_are_copied_and_database_references_updated(self):
        with TemporaryDirectory() as media_root:
            local_post_image = Path(media_root) / "post_images" / "legacy.png"
            local_post_image.parent.mkdir()
            local_post_image.write_bytes(b"legacy-post-image-bytes")
            local_profile_image = (
                Path(media_root) / "profile_pictures" / "legacy-profile.png"
            )
            local_profile_image.parent.mkdir()
            local_profile_image.write_bytes(b"legacy-profile-image-bytes")
            post = Post.objects.create(
                author=self.alice,
                body="Legacy photo",
                image="post_images/legacy.png",
            )
            self.alice.profile.picture = "profile_pictures/legacy-profile.png"
            self.alice.profile.save(update_fields=["picture"])

            remote_assets = {}
            upload_calls = []

            def resource(public_id, **kwargs):
                if public_id not in remote_assets:
                    from cloudinary.exceptions import NotFound

                    raise NotFound("missing")
                return {"public_id": public_id}

            def upload(content, public_id, **kwargs):
                remote_assets[public_id] = content.read()
                upload_calls.append(public_id)
                return {"public_id": public_id}

            storages = {
                "default": {
                    "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage"
                },
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
            }
            with override_settings(
                CLOUDINARY_URL="test-cloud-storage-enabled",
                MEDIA_ROOT=media_root,
                STORAGES=storages,
            ):
                with patch("cloudinary.api.resource", side_effect=resource):
                    with patch(
                        "cloudinary.uploader.upload",
                        side_effect=upload,
                    ):
                        output = StringIO()
                        call_command(
                            "migrate_media_to_cloudinary",
                            stdout=output,
                            stderr=StringIO(),
                        )
                        call_command(
                            "migrate_media_to_cloudinary",
                            stdout=output,
                            stderr=StringIO(),
                        )

            post.refresh_from_db()
            self.alice.profile.refresh_from_db()
            self.assertTrue(post.image.name.startswith("media/legacy_migration/"))
            self.assertTrue(
                self.alice.profile.picture.name.startswith(
                    "media/legacy_migration/"
                )
            )
            self.assertEqual(len(upload_calls), 2)
            self.assertEqual(
                remote_assets[post.image.name],
                b"legacy-post-image-bytes",
            )
            self.assertEqual(
                remote_assets[self.alice.profile.picture.name],
                b"legacy-profile-image-bytes",
            )
            self.assertIn("2 uploaded", output.getvalue())
            self.assertIn("2 already in Cloudinary", output.getvalue())

    def test_failed_legacy_upload_keeps_local_file_and_database_reference(self):
        with TemporaryDirectory() as media_root:
            local_image = Path(media_root) / "post_images" / "failure.png"
            local_image.parent.mkdir()
            local_image.write_bytes(b"keep-this-image")
            post = Post.objects.create(
                author=self.alice,
                body="Upload failure",
                image="post_images/failure.png",
            )
            original_name = post.image.name

            def missing_resource(public_id, **kwargs):
                from cloudinary.exceptions import NotFound

                raise NotFound("missing")

            from cloudinary.exceptions import Error

            storages = {
                "default": {
                    "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage"
                },
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
            }
            with override_settings(
                CLOUDINARY_URL="test-cloud-storage-enabled",
                MEDIA_ROOT=media_root,
                STORAGES=storages,
            ):
                with patch(
                    "cloudinary.api.resource",
                    side_effect=missing_resource,
                ):
                    with patch(
                        "cloudinary.uploader.upload",
                        side_effect=Error("upload unavailable"),
                    ):
                        with self.assertRaises(Error):
                            call_command(
                                "migrate_media_to_cloudinary",
                                stdout=StringIO(),
                                stderr=StringIO(),
                            )

            post.refresh_from_db()
            self.assertEqual(post.image.name, original_name)
            self.assertTrue(local_image.is_file())

    def test_missing_legacy_image_is_reported_without_changing_database_reference(self):
        from cloudinary.exceptions import NotFound

        with TemporaryDirectory() as media_root:
            post = Post.objects.create(
                author=self.alice,
                body="Missing legacy photo",
                image="post_images/missing.png",
            )
            storages = {
                "default": {
                    "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage"
                },
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
            }
            output = StringIO()
            with override_settings(
                CLOUDINARY_URL="test-cloud-storage-enabled",
                MEDIA_ROOT=media_root,
                STORAGES=storages,
            ):
                with patch(
                    "cloudinary.api.resource",
                    side_effect=NotFound("missing"),
                ):
                    call_command(
                        "migrate_media_to_cloudinary",
                        stdout=StringIO(),
                        stderr=output,
                    )

            post.refresh_from_db()
            self.assertEqual(post.image.name, "post_images/missing.png")
            self.assertIn("Missing legacy image: Post", output.getvalue())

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

