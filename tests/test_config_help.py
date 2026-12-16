"""Exercise Qt actions without opening the browser or modifying user settings."""
from unittest.mock import patch

from qt_fixture import WindowCase
from utilities import config


class ConfigHelp(WindowCase):
    def test_export_ini_without_overwriting_a_csv_or_implicit_destination(self):
        w = self.boot()
        old_path = w.selected_config_save_path
        target = self.root / 'settings'
        csv = self.root / 'measured.csv'
        csv.write_text('160,8\n')
        with patch('mmc.QFileDialog.getSaveFileName', return_value=('', '')) as select:
            w.config_export()
            self.assertEqual(w.selected_config_save_path, old_path)
            self.assertIn('*.ini', select.call_args.kwargs['filter'])
            select.return_value = (str(csv), '')
            w.config_export()
            self.assertEqual(csv.read_text(), '160,8\n')
            self.assertTrue(self.errors)
            self.errors.clear()
            select.return_value = (str(target), '')
            w.config_export()
            path = target.with_suffix('.ini')
            self.assertEqual(config.load_config(str(path), True)['measurementSign'], w.mes_sign)
            self.assertEqual(w.selected_config_save_path, str(path))
            saved = path.read_bytes()
            w.mes_sign *= -1
            with patch.object(w, 'QMessageBoxQuestion', return_value=0):
                w.config_export()
            self.assertEqual(path.read_bytes(), saved)
            self.assertFalse(self.errors)

    def test_import_legacy_ini_and_reject_measurement(self):
        w = self.boot()
        legacy = self.root / 'legacy.csv'
        config.save_config(str(legacy), mes_sign=-1)
        with patch('mmc.QFileDialog.getOpenFileName', return_value=(str(legacy), '')) as select:
            w.config_import()
            self.assertEqual(w.mes_sign, -1)
            self.assertIn('*.ini', select.call_args.kwargs['filter'])
            self.assertIn('*.csv', select.call_args.kwargs['filter'])
            self.assertFalse(self.errors)
            legacy.write_text('160,2\n')
            w.config_import()
            self.assertTrue(self.errors)
            self.assertEqual(w.mes_sign, -1)
            self.assertEqual(legacy.read_text(), '160,2\n')

    def test_help_opens_local_workflow_original_pdf_and_license(self):
        w = self.boot()
        with patch('mmc.webbrowser.open', return_value=True) as launch:
            w.actionManual_2.trigger()
            self.app.processEvents()
            self.assertTrue(w.help_dialog.isVisible())
            self.assertIn('MMCS.exe', w.help_dialog.browser.toPlainText())
            launch.assert_not_called()
            w.help_dialog.close()
            w.actionOriginalManual.trigger()
            self.assertTrue(launch.call_args.args[0].startswith('file:'))
            self.assertTrue(launch.call_args.args[0].endswith('documentation/manual.pdf'))
            w.actionSource_Code.trigger()
            self.assertEqual(launch.call_args.args[0], 'https://github.com/zxc-1/MMC')
            w.actionLicensing.trigger()
            self.assertIn('GNU GENERAL PUBLIC LICENSE', w.help_dialog.browser.toPlainText())
            w.help_dialog.close()
            self.assertFalse(self.errors)
