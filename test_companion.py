import unittest
from companion import care, pocket_profile


class BridgeTests(unittest.TestCase):
    def test_only_one_selected_pet_and_original_id_reach_owner_care(self):
        calls = []
        def core(path,body):
            calls.append((path,body.copy()))
            return {'receipt_id':'r','grains':11,'results':[{'status':'fed','pet_id':'pet-1','growth_delta':2}]}
        body=dict(action='feed',scope='selected',pet_ids=['pet-1'],request_id='passport-'+'7'*32)
        self.assertEqual(care(core,{'pet-1'},body)['pantry']['grains'],11)
        self.assertEqual(calls,[('/api/care',body)])
        for change in ({'scope':'all'},{'pet_ids':['pet-2']},{'pet_ids':['pet-1','pet-2']}):
            with self.assertRaises(ValueError): care(core,{'pet-1'},dict(body,**change))
        self.assertEqual(len(calls),1)
    def test_hungry_public_pet_keeps_its_six_traits(self):
        from device.pet_mood import TRAITS
        traits=dict.fromkeys(TRAITS,55)
        p=pocket_profile(dict(id='a',traits=traits,satiety=12))
        self.assertEqual((p['personality'],p['wish']['action']),(traits,'feed'))


class UpgradeTests(unittest.TestCase):
    def test_upgraded_room_owns_connection_and_skips_standalone_listener(self):
        from unittest.mock import patch
        import companion
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder, patch('sys.argv',['companion.py','--data',folder]), patch.object(companion,'Room') as room, patch.object(companion,'serve') as serve:
            room.return_value.url='http://127.0.0.1:8767'
            room.return_value.api.return_value={'address_update':True}
            companion.main()
            serve.assert_not_called()
