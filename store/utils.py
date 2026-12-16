"""
Backwards-compatible re-exports for notification helpers.
Implementation lives in `store.services.notification_service`.
"""

from store.services.notification_service import (
    send_order_status_email,
    send_price_drop_email,
)

__all__ = ['send_order_status_email', 'send_price_drop_email']
