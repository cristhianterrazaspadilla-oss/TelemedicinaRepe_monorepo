"""Errors shared by the Groq inference adapters."""

class ProviderUnavailable(Exception):
    pass


class ProviderTimeout(Exception):
    pass


class ProviderRateLimited(Exception):
    pass


class ProviderInvalid(Exception):
    pass
