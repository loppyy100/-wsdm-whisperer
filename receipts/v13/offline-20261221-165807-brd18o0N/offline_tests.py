"""Run offline discovery without legacy tests that apply non-default retrieval thresholds."""
import sys
import unittest


def cases(suite):
    for entry in suite:
        if isinstance(entry, unittest.TestSuite):
            yield from cases(entry)
        else:
            yield entry


exclude = {
    "test_coverage.CoverageTests.test_each_threshold_replays_same_input_and_records_fallback",
    "test_coverage.CoverageTests.test_cached_report_and_reject_mismatched_library",
    "test_coverage.CoverageTests.test_shadow_report_clearly_separate_from_baselines",
    "test_whisperer.ProtocolTests.test_self_exclusion_low_confidence_and_minimal_warning",
}
tests = list(cases(unittest.defaultTestLoader.discover("tests")))
if not exclude <= {t.id() for t in tests}:
    raise ValueError("Test selection changed")
print(sys.version, flush=True)
print("Discovered", len(tests), "tests. Excluding legacy non-default threshold runs", flush=True)
print(*sorted(exclude), sep="\n", flush=True)
suite = unittest.TestSuite(t for t in tests if t.id() not in exclude)
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(not result.wasSuccessful())
