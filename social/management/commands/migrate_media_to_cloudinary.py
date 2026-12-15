import posixpath

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.management.base import BaseCommand, CommandError

from social.models import Post, Profile


class Command(BaseCommand):
    help = "Copy recoverable local post and profile images to Cloudinary."

    def handle(self, *args, **options):
        cloudinary_backend = "cloudinary_storage.storage.MediaCloudinaryStorage"
        if (
            not getattr(settings, "CLOUDINARY_URL", None)
            or settings.STORAGES["default"]["BACKEND"] != cloudinary_backend
        ):
            raise CommandError(
                "Configure CLOUDINARY_URL and Cloudinary media storage before "
                "migrating local images."
            )

        import cloudinary.api
        import cloudinary.exceptions
        import cloudinary.uploader

        legacy_storage = FileSystemStorage(location=settings.MEDIA_ROOT)
        prefix = settings.MEDIA_URL.strip("/")
        migrated = 0
        already_cloud = 0
        missing = 0

        for model, field_name in ((Post, "image"), (Profile, "picture")):
            for object_id, name in model._base_manager.exclude(
                **{field_name: ""}
            ).values_list("pk", field_name).iterator():
                public_id_parts = [
                    part
                    for part in (
                        prefix,
                        "legacy_migration",
                        model._meta.app_label,
                        model._meta.model_name,
                        str(object_id),
                    )
                    if part
                ]
                public_id = posixpath.join(*public_id_parts)
                try:
                    asset = cloudinary.api.resource(
                        public_id,
                        resource_type="image",
                    )
                except cloudinary.exceptions.NotFound:
                    asset = None

                if asset:
                    model._base_manager.filter(pk=object_id).update(
                        **{field_name: asset["public_id"]}
                    )
                    already_cloud += 1
                    continue
                if not legacy_storage.exists(name):
                    missing += 1
                    self.stderr.write(
                        f"Missing legacy image: {model.__name__} {object_id} ({name})"
                    )
                    continue

                with legacy_storage.open(name, "rb") as image_file:
                    try:
                        asset = cloudinary.uploader.upload(
                            image_file,
                            public_id=public_id,
                            resource_type="image",
                            overwrite=False,
                            unique_filename=False,
                        )
                    except cloudinary.exceptions.Error as upload_error:
                        try:
                            asset = cloudinary.api.resource(
                                public_id,
                                resource_type="image",
                            )
                        except cloudinary.exceptions.NotFound:
                            raise upload_error
                model._base_manager.filter(pk=object_id).update(
                    **{field_name: asset["public_id"]}
                )
                migrated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Cloudinary media migration complete: {migrated} uploaded, "
                f"{already_cloud} already in Cloudinary, {missing} missing locally."
            )
        )
