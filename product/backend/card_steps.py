"""Step one then step two, for the Mac and Linux cards.

Windows wires the same flow inside main.py. Here it is one class both cards
share, so the Mac and Linux never drift apart: each card only says how it
writes into a text box and what to do after a write.
"""

import local_model
import prompt_trim
import review_card
import suggestion_engine
from engine import llm_titles

AI_ERROR = None  # why the engine did not load, for --check

# Desktop AI apps, by the name the system shows for them.
AI_APP_NAMES = {"claude", "chatgpt"}


def compress_here(app_name, window_title):
    """Compress is for prompts: an AI app or an AI chat tab. Everywhere else
    the card only fixes, as on Windows."""
    return (app_name or "").strip().lower() in AI_APP_NAMES or (
        llm_titles._llm_title_match(window_title or "") is not None
    )


def ai_available():
    """True when the AI engine ships in this build. The model itself is a
    separate one time download, fetched the first time Compress is clicked."""
    global AI_ERROR
    try:
        import onnxruntime_genai  # noqa: F401

        return True
    except Exception as exc:
        AI_ERROR = "%s: %s" % (type(exc).__name__, exc)
        return False


def ai_status():
    """One line on the AI step, for --check."""
    if not ai_available():
        return "the AI engine: missing, so only spelling and grammar (%s)" % AI_ERROR
    return "the AI engine loads; model %s" % (
        "downloaded"
        if local_model.is_model_downloaded()
        else "not downloaded yet, fetched on the first Compress"
    )


class TwoSteps:
    """Needs self.root, self.popup, self.text, self.where, self.ai,
    self.on_applied, and the two methods below."""

    def write(self, text):
        """Write text into the captured box. Returns how, or None if refused."""
        raise NotImplementedError

    def hand_back(self):
        """After a write, give the user their app back. Nothing by default."""

    def apply(self, checked):
        """Apply the ticked suggestions to the box the card was opened on.

        With nothing ticked there is nothing to write: without the AI that is
        a dismissal, with it the button was Compress, as on Windows.
        """
        fixed = suggestion_engine.apply_suggestions(self.text, checked) if checked else self.text
        how = None
        if fixed != self.text:
            how = self.write(fixed)
        self.applied = how
        if not self.ai or (fixed != self.text and how is None):
            # No AI, or a write that did not land: step one is the whole job.
            self.popup.dismiss()
        elif not checked:
            # Nothing to fix, so the card's button was Compress itself.
            self.compress(fixed)
        else:
            # Same as Windows: step one collapses to a receipt and step two
            # waits for an explicit Compress, never starting on its own.
            x, y = self.where
            go = lambda: self.compress(fixed)  # noqa: E731
            enough = len(fixed.strip()) >= (review_card.MIN_TEXT_LENGTH_TO_ANALYZE or 20)
            if not self.popup.collapse_step1(len(checked), go, enough):
                self.popup.show_compress_offer(x, y, go, enough)
        # Clicking the card made Comprsly the active app on a Mac; hand the
        # user's app back last, so whatever the card does next is already on screen.
        self.hand_back()
        if self.on_applied is not None:
            self.on_applied(fixed, how)
        return how

    def compress(self, source):
        """Step two: cut the padding from the already cleaned text, shown side
        by side, and written back only on its own Apply. No model."""
        x, y = self.where
        trimmed = prompt_trim.trim(source)
        if trimmed == source:
            self.popup.show_error(x, y, "Nothing to cut. This prompt is already tight.")
            return
        self.popup.show_compress_result(x, y, source, trimmed, lambda: self._apply_rewrite(trimmed))

    def _apply_rewrite(self, rewritten):
        how = self.write(rewritten)
        self.applied = how
        self.popup.dismiss()
        self.hand_back()
        if self.on_applied is not None:
            self.on_applied(rewritten, how)
