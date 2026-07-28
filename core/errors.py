"""Typed exceptions raised by the validation gate and core modules."""


class JamError(Exception):
    """Base class for project errors."""


class UnsafeGeneratedContent(JamError):
    """Generated text contains prohibited clinical language (spec section 19.2)."""

    def __init__(self, matches: list[str]):
        self.matches = matches
        super().__init__(f"prohibited phrases found: {matches}")


class UngroundedReference(JamError):
    """Generated output references an ID that is not in the allowed registry."""


class RuleViolation(JamError):
    """Generated output breaks a business rule (spec section 13.4)."""
