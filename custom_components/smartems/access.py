"""Access checks for the dashboard and SmartEMS controls."""
from homeassistant.exceptions import Unauthorized


def can_view(user, config):
    return user.is_admin or (
        user.is_active and user.id == config.get("viewer_user_id")
    )


async def require_admin_context(hass, context):
    """Allow system actions and require admin rights for user-originated writes."""
    if context is None or context.user_id is None:
        return
    user = await hass.auth.async_get_user(context.user_id)
    if user is None or not user.is_active or not user.is_admin:
        raise Unauthorized()
