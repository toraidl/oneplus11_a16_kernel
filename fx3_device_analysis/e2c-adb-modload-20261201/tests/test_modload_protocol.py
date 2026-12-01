import unittest
from pathlib import Path

from tools.modload_protocol import EEXIST, ModloadSession, parse_modules_load, parse_options

ROOT = Path(__file__).resolve().parents[3]
TASK = Path(__file__).resolve().parents[1]
MODULES = ROOT / "fx3_device_analysis/phase2-ufs-e4-20261130/candidate/modules.load"
OPTIONS = TASK / "fixtures/modules.options"


class ModloadProtocolTests(unittest.TestCase):
    def make_session(self, emit):
        return ModloadSession.from_files(MODULES, OPTIONS, emit)

    def test_stock_order_and_parameter_map(self):
        modules = parse_modules_load(MODULES.read_text())
        options = parse_options(OPTIONS.read_text())
        self.assertEqual(len(modules), 50)
        self.assertEqual(modules[0], "qcom-scm.ko")
        self.assertEqual(modules[21], "arm_smmu.ko")
        self.assertEqual(modules[-1], "ufs_qcom.ko")
        self.assertEqual(options, {
            "arm_smmu": "disable_bypass=0",
            "qcom-scm": "download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1",
        })

    def test_loadnext_emits_begin_before_single_call_and_done_after_last(self):
        transcript = []
        calls = []
        session = self.make_session(transcript.append)

        def loader(name, params):
            calls.append((name, params))
            self.assertEqual(transcript[-1], f"MODLOAD_BEGIN index={len(calls)} name={name}")
            return 0

        self.assertTrue(session.run_command("loadnext", loader))
        self.assertEqual(calls, [("qcom-scm.ko", parse_options(OPTIONS.read_text())["qcom-scm"])])
        self.assertEqual(transcript, [
            "MODLOAD_BEGIN index=1 name=qcom-scm.ko",
            "MODLOAD index=1 name=qcom-scm.ko rc=0 status=loaded",
        ])

        for _ in range(49):
            session.run_command("loadnext", loader)
        self.assertEqual(transcript[-2], "MODLOAD index=50 name=ufs_qcom.ko rc=0 status=loaded")
        self.assertEqual(transcript[-1], "MODLOAD_DONE count=50")
        before = len(calls)
        self.assertFalse(session.run_command("loadnext", loader))
        self.assertEqual(len(calls), before)
        self.assertEqual(transcript.count("MODLOAD_DONE count=50"), 1)

    def test_loadall_marks_eexist_and_errors_without_retry(self):
        transcript = []
        calls = []
        session = self.make_session(transcript.append)

        def loader(name, params):
            calls.append((name, params))
            if name == "qcom-scm.ko":
                return EEXIST
            if name == "qcom_ipc_logging.ko":
                return -5
            return 0

        self.assertTrue(session.run_command("loadall", loader))
        self.assertEqual(len(calls), 50)
        self.assertEqual(transcript[:4], [
            "MODLOAD_BEGIN index=1 name=qcom-scm.ko",
            "MODLOAD index=1 name=qcom-scm.ko rc=-17 status=already_loaded",
            "MODLOAD_BEGIN index=2 name=qcom_ipc_logging.ko",
            "MODLOAD index=2 name=qcom_ipc_logging.ko rc=-5 status=error",
        ])
        self.assertEqual(sum(1 for name, _ in calls if name == "qcom-scm.ko"), 1)
        self.assertEqual(transcript[-1], "MODLOAD_DONE count=50")

    def test_parameters_are_passed_only_to_configured_modules(self):
        transcript = []
        seen = []
        session = self.make_session(transcript.append)
        for _ in range(23):
            session.next_one(lambda name, params: seen.append((name, params)) or 0)
        self.assertEqual(seen[0], (
            "qcom-scm.ko",
            "download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1",
        ))
        self.assertEqual(seen[21], ("arm_smmu.ko", "disable_bypass=0"))
        self.assertTrue(all(params == "" for name, params in seen if name not in ("qcom-scm.ko", "arm_smmu.ko")))

    def test_unknown_command_does_not_call_loader(self):
        transcript = []
        session = self.make_session(transcript.append)
        self.assertFalse(session.run_command("phase2-exit", lambda *_: self.fail("must not load")))
        self.assertEqual(transcript, [])


if __name__ == "__main__":
    unittest.main()
