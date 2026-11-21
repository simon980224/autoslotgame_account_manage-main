"""Managed v2-compatible Proxy provider registry.

The literal credentials in this private repository are migrated mechanically
from the verified v2 tag.  Callers must use ``parse_proxy_connection`` and must
never display this registry or include it in exception messages.
"""

from .models import ProxyProvider


# Populated from the verified v2 source without changing its prefix, password,
# or host-override values.  Do not print or serialize this tuple.
DEFAULT_PROXY_PROVIDERS: tuple[ProxyProvider, ...] = (
    ProxyProvider(username_prefix='W', password='Vicky861124', host_override=None),
    ProxyProvider(username_prefix='O', password='_Vicky861124', host_override='disp.oxylabs.io'),
)
