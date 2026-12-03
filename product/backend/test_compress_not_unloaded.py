"""A compress counts as in use for its whole run, so the idle unloader leaves
the model alone even when loading and reading the prompt take longer than the
idle limit. That gap crashed compresses on slow machines."""

import unittest

import local_model


class ACompressIsInUseForItsWholeRun(unittest.TestCase):
    def test_both_entry_points_mark_themselves_in_flight(self):
        seen = []
        for public, inner in (
            ("rewrite_prompt", "_rewrite_prompt"),
            ("rewrite_prompt_cached", "_rewrite_prompt_cached"),
        ):
            original = getattr(local_model, inner)
            setattr(
                local_model,
                inner,
                lambda *a, **k: seen.append(local_model._inflight[0]) or ("ok", None),
            )
            try:
                self.assertEqual(("ok", None), getattr(local_model, public)("text"))
            finally:
                setattr(local_model, inner, original)
        self.assertEqual([1, 1], seen)
        self.assertEqual(0, local_model._inflight[0])

    def test_a_failing_compress_still_clears_the_mark(self):
        original = local_model._rewrite_prompt

        def boom(*a, **k):
            raise RuntimeError("model fell over")

        local_model._rewrite_prompt = boom
        try:
            with self.assertRaises(RuntimeError):
                local_model.rewrite_prompt("text")
        finally:
            local_model._rewrite_prompt = original
        self.assertEqual(0, local_model._inflight[0])


class AColdWorkerGetsTimeToLoad(unittest.TestCase):
    def test_fresh_or_idle_workers_get_the_long_wait(self):
        import time
        import types

        fresh = types.SimpleNamespace()
        warm = types.SimpleNamespace(last_done=time.time())
        idle = types.SimpleNamespace(last_done=time.time() - 3600)
        self.assertEqual(local_model._WORKER_COLD_TIMEOUT, local_model._timeout_for(fresh))
        self.assertEqual(local_model._WORKER_REQUEST_TIMEOUT, local_model._timeout_for(warm))
        self.assertEqual(local_model._WORKER_COLD_TIMEOUT, local_model._timeout_for(idle))


class AShortDownloadIsNotFinished(unittest.TestCase):
    def test_cut_off_file_raises_so_it_retries(self):
        with self.assertRaises(IOError):
            local_model._check_complete("1000", 400)
        local_model._check_complete("1000", 1000)
        local_model._check_complete(None, 400)  # no size sent: nothing to check


if __name__ == "__main__":
    unittest.main()
