"""Inert files and fake children only; never request images or run the real batch."""
import copy
import importlib.util
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import zipfile

from PIL import Image, ImageDraw
import batch
import finish
import individual
import review


class ArtControls(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='seasonal-art-control-')))
        self.plant = finish.PLANTS[0]
        self.name = self.plant[0]
        self.key = self.name,'bloom'
        self.src,self.tex,prompt = finish.asset_paths(self.root,*self.key)
        self.src.parent.mkdir(parents=True)
        with Image.new('RGB',(256,256),(0,0,255)) as raw:
            draw = ImageDraw.Draw(raw)
            draw.rectangle((117,55,139,246),fill=(24,130,56))
            draw.rectangle((70,38,186,99),fill=(238,90,66))
            raw.save(self.src)
        prompt.parent.mkdir(parents=True); prompt.write_text('synthetic prompt')
        self.label = self.root/'.jobs'/self.name/'bloom.json'
        self.label.parent.mkdir(parents=True)
        self.marker = self.label.with_suffix('.source')
        self.marker.write_text('/mock/generated/synthetic.png\n')
        self.approved = finish.process(self.plant,'bloom',root=self.root)
        self.manifest = self.root/'processing-manifest.json'
        self.manifest.write_text(json.dumps(dict(assets=[self.approved])))

    def test_native_log_respects_configured_home_and_never_adopts_linked_images(self):
        sid = '98dcda24-56f5-4300-8264-b74ca201e003'
        home = self.root/'alternate home'
        session = home/'generated_images'/sid
        session.mkdir(parents=True)
        native = session/'native-render.png'
        native.write_bytes(self.src.read_bytes())
        log = self.root/'synthetic.log'
        out = self.root/'recovered'/'source.png'
        with patch.dict(individual.os.environ, {'CODEX_HOME': str(home)}):
            log.write_text(str(native)+'\n')
            individual.save_native(log,out)
            self.assertEqual(native.read_bytes(),out.read_bytes())
            self.assertEqual(str(native)+'\n',log.with_suffix('.source').read_text())
            self.assertEqual({native},individual.native_paths('session id: '+sid+'\n'))
            self.assertEqual(set(),individual.native_paths('/prefix'+str(native)+'\n'))
            linked = session/'linked.png'
            linked.symlink_to(self.src)
            self.assertEqual(set(),individual.native_paths(str(linked)+'\n'))
            (session/'second-render.png').write_bytes(native.read_bytes())
            log.write_text('session id: '+sid+'\n')
            with self.assertRaises(individual.RecoveryBlocked):
                individual.save_native(log,self.root/'ambiguous.png')
            self.assertFalse((self.root/'ambiguous.png').exists())

    def test_empty_job_directory_is_initialized_before_taking_batch_lock(self):
        clean = self.root/'clean'
        clean.mkdir()
        with patch.object(batch,'ROOT',clean), patch.object(batch,'run') as run:
            batch.main()
            run.assert_called_once()
            self.assertTrue((clean/'.jobs/lock').is_file())
            self.assertFalse((clean/'processing-manifest.json').exists())

    def test_archived_provenance_repairs_without_a_local_source_marker(self):
        self.marker.unlink(); self.label.unlink(); self.tex.unlink()
        rebuilt = batch.recover_pair(self.root,self.plant,'bloom',self.approved)
        self.assertEqual(rebuilt['native_id'],self.approved['native_id'])
        self.assertEqual(rebuilt['texture_sha256'],self.approved['texture_sha256'])
        self.assertTrue(self.label.is_file())
        self.label.write_text('{')
        self.assertEqual(self.approved['texture_sha256'],batch.recover_pair(self.root,self.plant,'bloom',self.approved)['texture_sha256'])
        self.assertEqual(self.name,json.loads(self.label.read_text())['species'])

    def test_missing_committed_pair_does_not_rewrite_manifest(self):
        original = self.manifest.read_bytes()
        self.tex.unlink()
        with patch.object(batch,'process',side_effect=ValueError('unusable sprite')), self.assertRaisesRegex(ValueError,'unusable'):
            batch.recover_pair(self.root,self.plant,'bloom',self.approved)
        with self.assertRaisesRegex(ValueError,'Refusing to replace committed provenance'):
            batch.publish(self.root,'Started',{self.key:self.approved},{self.key:self.approved},{})
        self.assertEqual(original,self.manifest.read_bytes())
        self.assertFalse((self.root/'STATUS.txt').exists())
        self.assertEqual(0,batch.publish(self.root,'partial',{}, {self.key:self.approved}, {}))
        self.assertEqual([],json.loads(self.manifest.read_text())['assets'])

    def test_native_edit_dependency_is_only_a_verified_matching_file(self):
        self.assertFalse(batch.master_ready(self.root,{},self.name,'cut'))
        self.assertTrue(batch.master_ready(self.root,{self.key:self.approved},self.name,'cut'))
        self.src.write_bytes(b'different art')
        self.assertFalse(batch.master_ready(self.root,{self.key:self.approved},self.name,'cut'))
        self.src.unlink(); self.src.mkdir()
        with (patch.object(individual,'ROOT',self.root), patch.object(individual,'STOP',threading.Event()),
                patch.object(individual.subprocess,'Popen') as child):
            with self.assertRaisesRegex(ValueError,'Missing full-bloom reference file'):
                individual.generate(self.plant,'cut')
            child.assert_not_called()

    def test_known_launch_failure_can_retry_but_old_quota_never_stops_fresh_work(self):
        self.src.unlink()
        log = self.label.with_suffix('.log')
        with (patch.object(individual,'ROOT',self.root), patch.object(individual,'STOP',threading.Event()),
                patch.object(individual.subprocess,'Popen',side_effect=OSError('missing tool'))):
            with self.assertRaisesRegex(OSError,'missing tool'): individual.generate(self.plant,'bloom')
            self.assertFalse(log.exists())
            self.assertEqual(len(list(log.parent.glob('bloom.launch-failed-*.log'))),1)
        log.write_text('quota exhausted on previous invocation')
        with (patch.object(individual,'ROOT',self.root), patch.object(individual,'STOP',threading.Event()),
                patch.object(individual.subprocess,'Popen') as child):
            with self.assertRaises(individual.RecoveryBlocked): individual.generate(self.plant,'bloom')
            self.assertFalse(individual.STOP.is_set())
            child.assert_not_called()
        log.unlink()
        with (patch.object(individual,'ROOT',self.root), patch.object(individual,'STOP',threading.Event()),
                patch.object(individual.subprocess,'Popen',return_value=Mock(pid=555)) as child, patch.object(individual,'save_native') as saved):
            individual.generate(self.plant,'bloom')
            child.assert_called_once()
            saved.assert_called_once_with(log,self.src,current_attempt=True)

    def test_timeout_escalates_the_owned_group_even_after_the_leader_exits(self):
        process = Mock(pid=555)
        timeout = subprocess.TimeoutExpired('synthetic', 420)
        process.wait.side_effect = [timeout,0]
        with patch.object(individual.os,'killpg') as kill, patch.object(individual.os,'waitid',return_value=object()):
            with self.assertRaises(subprocess.TimeoutExpired) as failure:
                individual.wait_native(process)
            self.assertIs(timeout,failure.exception)
            self.assertEqual([((555,signal.SIGTERM),{}),((555,signal.SIGKILL),{})],kill.call_args_list)
            self.assertEqual([ ((),{'timeout':420}), ((),{}) ],process.wait.call_args_list)

    def test_plate_cache_tracks_removed_keys_and_empty_owned_plate(self):
        path = self.root/'review'; path.mkdir()
        with (patch.object(review,'ROOT',self.root), patch.object(review,'REVIEW',path),
                patch.object(review,'assets',{self.key:self.approved}), patch.object(review,'put',wraps=review.put) as put):
            second = copy.deepcopy(self.approved); second['texture_sha256'] = 'b'*64
            review.assets[self.name,'dormant'] = second
            plate = review.stage_sheet([self.plant],'Fixture flowers',1)
            old = finish.digest(plate)
            review.assets.pop((self.name,'dormant'))
            review.stage_sheet([self.plant],'Fixture flowers',1)
            self.assertNotEqual(old,finish.digest(plate))
            self.assertEqual(12,put.call_count)
            review.assets.clear()
            self.assertIsNone(review.stage_sheet([self.plant],'Fixture flowers',1))
            self.assertFalse(plate.exists())

    def test_both_archive_memberships_revalidate_without_packaging_real_assets(self):
        roles = [('tiny-textures.zip',[self.tex],False),('tiny-originals.zip',[self.src],True)]
        self.assertTrue(review.ensure_bundle_pair(self.root,roles))
        self.assertFalse(review.ensure_bundle_pair(self.root,roles))
        (self.root/'tiny-textures.zip').unlink()
        self.assertTrue(review.ensure_bundle_pair(self.root,roles))
        self.tex.write_bytes(b'new synthetic byte identity')
        self.assertTrue(review.ensure_bundle_pair(self.root,roles))
        with zipfile.ZipFile(self.root/'tiny-textures.zip') as archive:
            self.assertEqual(b'new synthetic byte identity',archive.read(self.tex.relative_to(self.root).as_posix()))
        with self.assertRaisesRegex(ValueError,'Missing or changed'):
            review.validated_assets(self.root,{self.key:self.approved},True)

    def test_duplicate_verified_image_bytes_do_not_qualify_for_complete_bundles(self):
        src,tex,prompt = finish.asset_paths(self.root,self.name,'leafy')
        src.write_bytes(self.src.read_bytes()); tex.write_bytes(self.tex.read_bytes())
        cloned = dict(self.approved, stage='leafy', original=src.relative_to(self.root).as_posix(),
                      texture=tex.relative_to(self.root).as_posix(), prompt=prompt.relative_to(self.root).as_posix(),
                      reference=self.src.relative_to(self.root).as_posix())
        with self.assertRaisesRegex(ValueError,'Duplicate complete bundle inputs'):
            review.validated_assets(self.root,{self.key:self.approved,(self.name,'leafy'):cloned},True)

    def test_duplicate_catalogue_rows_fail_before_any_generated_asset_change(self):
        source = self.root/'species.tsv'
        source.write_text('slug\tgroup\tinspiration\tdesc\nmy_flower\ttall\tpretty\tfirst\nmy_flower\ttall\tpretty\tsecond\n')
        with self.assertRaisesRegex(ValueError,'Duplicate plant slug'):
            finish.read_species(source)
        repo_generate = finish.ROOT.parents[1]/'generate.py'
        module = importlib.util.spec_from_file_location('flora_generate',repo_generate)
        generator = importlib.util.module_from_spec(module)
        module.loader.exec_module(generator)
        for group in ('tall','shrub'):
            source.write_text(f'slug\tgroup\nmy_flower\ttall\nmy_flower\t{group}\n')
            with self.assertRaisesRegex(ValueError,'Duplicate art catalogue slug'):
                generator.species_groups(source)
