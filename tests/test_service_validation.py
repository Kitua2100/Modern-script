import unittest
from unittest.mock import patch
from types import SimpleNamespace
from lib.service_validation import xray_document,validate_xray
from lib.xray_config import candidate_inbound

class ServiceTests(unittest.TestCase):
    def test_document(self):
        item=candidate_inbound("vless",8443,[])
        self.assertEqual(xray_document([item])["inbounds"],[item])
        with self.assertRaises(ValueError):
            xray_document([item,item])

    @patch("lib.service_validation.subprocess.run")
    def test_validation(self,run):
        run.return_value=SimpleNamespace(returncode=0)
        self.assertTrue(validate_xray(xray_document([])))
        run.return_value=SimpleNamespace(returncode=1)
        with self.assertRaises(ValueError):
            validate_xray(xray_document([]))
