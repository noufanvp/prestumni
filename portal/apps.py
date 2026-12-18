from django.apps import AppConfig


class PortalConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'portal'

    def ready(self):
        from django.db.models.signals import pre_save
        from portal.image_utils import optimize_model_images

        pre_save.connect(optimize_model_images, dispatch_uid="portal_optimize_model_images")
