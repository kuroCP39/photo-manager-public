import unittest
from unittest import mock
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("hdd_broker",Path(__file__).with_name("hdd-broker.py"))
broker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(broker)

class Tests(unittest.TestCase):
    def setUp(self):
        broker.configure(dict(project="/srv/repo",user="test",project_name="photo-manager",uuid="TEST",
            uid=1234,gid=5678,media_path="/disk/photos",data_path="/srv/data",mount_path="/disk",fstype="ext4"))
        patch=mock.patch.object(broker,"assert_deployment_unchanged")
        patch.start()
        self.addCleanup(patch.stop)
    def test_unknown_operation(self):
        self.assertFalse(broker.execute("sh")["ok"])
    def test_busy(self):
        with broker.LOCK:
            self.assertTrue(broker.execute("eject")["busy"])
    def test_other_disk_untouched(self):
        with mock.patch.object(broker,"mount_info",return_value={}),mock.patch.object(broker,"identity",return_value=False),mock.patch.object(broker,"stop") as stop:
            self.assertFalse(broker.execute("eject")["ok"])
            stop.assert_not_called()
    def test_stop_only_hdd_dependent_services(self):
        with mock.patch.object(broker,"COMPOSE",["docker","compose"]),mock.patch.object(broker,"run",side_effect=[mock.Mock(stdout=""),mock.Mock(stdout=""),mock.Mock(stdout=""),mock.Mock(stdout="[]")]) as run:
            broker.stop()
            self.assertEqual(run.call_args_list[2].args[0],["docker","compose","stop","-t","60","photo-manager","photo-manager-scan"])
    def test_unmount_failure(self):
        with mock.patch.object(broker,"mount_info",return_value={"id":1}),mock.patch.object(broker,"run"):
            with self.assertRaises(RuntimeError):broker.unmount()
    def test_fstab_mismatch_no_stop(self):
        with mock.patch.object(broker,"DEVICE",mock.Mock(exists=lambda:True)),mock.patch.object(broker,"fstab_matches",return_value=False),mock.patch.object(broker,"stop") as stop:
            self.assertFalse(broker.execute("connect")["ok"])
            stop.assert_not_called()
    def test_invalid_marker_no_start(self):
        with mock.patch.object(broker,"DEVICE",mock.Mock(exists=lambda:True)),mock.patch.object(broker,"fstab_matches",return_value=True),mock.patch.object(broker,"mount_info",return_value=None),mock.patch.object(broker,"stop"),mock.patch.object(broker,"valid",return_value=False),mock.patch.object(broker,"run") as run:
            self.assertFalse(broker.execute("connect")["ok"])
            run.assert_called_once_with(["mount",str(broker.MOUNT)],timeout=60)

    def test_configured_paths(self):
        self.assertEqual(str(broker.MARKER),"/disk/photos/.photo-manager-storage-id")
        self.assertEqual(str(broker.MOUNT),"/disk")
        self.assertEqual(broker.FSTYPE,"ext4")
        self.assertIn("/srv/repo/.env",broker.COMPOSE)
    def test_running_container_mismatch_refuses_stop(self):
        with mock.patch.object(broker,"run",side_effect=[mock.Mock(stdout="abc"),mock.Mock(stdout='[{"Destination":"/data/Memory","Source":"/wrong"}]')]) as run:
            with self.assertRaises(RuntimeError):broker.stop()
            self.assertEqual(run.call_count,2)

if __name__=="__main__":unittest.main()
