"""Public prompt builder API."""

from ctxforge.core.injection import SimpleInjection


class PromptBuilder(SimpleInjection):
    """Build a context-injected prompt from a profile and user input."""
