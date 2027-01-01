import datetime as dt
import json
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import publish_cf as p


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.remote = self.root/'remote.git'
        self.repo = self.root/'publisher'
        self.other = self.root/'other'
        subprocess.run(['git', 'init', '--bare', '--initial-branch=main', str(self.remote)], check=True, capture_output=True)
        subprocess.run(['git', 'clone', str(self.remote), str(self.repo)], check=True, capture_output=True)
        self.configure(self.repo)
        (self.repo/'README.md').write_text('initial')
        p.git(self.repo, 'add', '.')
        p.git(self.repo, 'commit', '-m', 'initial')
        p.git(self.repo, 'push', 'origin', 'main')
        subprocess.run(['git', 'clone', str(self.remote), str(self.other)], check=True, capture_output=True)
        self.configure(self.other)
        self.now = dt.datetime(2026, 10, 17, 12, tzinfo=dt.timezone.utc)
        self.source = self.root/'export.json'
        self.source.write_text(json.dumps({'stand':'2026-10-17 11:00 UTC', 'anzahl':1, 'kandidaten':[{'ticker':'MSFT'}]}))

    def configure(self, repo):
        p.git(repo, 'config', 'user.name', 'test')
        p.git(repo, 'config', 'user.email', 'test@example.invalid')

    def advance(self, conflict=False):
        f = self.other/p.TARGET if conflict else self.other/'other.txt'
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('competing data')
        p.git(self.other, 'add', '.')
        p.git(self.other, 'commit', '-m', 'concurrent update')
        p.git(self.other, 'push', 'origin', 'main')

    def test_publish_and_no_change(self):
        self.assertEqual(p.publish(self.repo, self.source, self.now), 'published')
        self.assertEqual(p.publish(self.repo, self.source, self.now), 'unchanged')

    def test_history_recovers_before_partial_snapshot_and_publish_guards_loss(self):
        from export_continuity import snapshots, baseline
        full={'stand':'2026-10-17 10:00 UTC','kandidaten':[
            {'ticker':'X'+str(i),'listing_symbol':'NYSE:X'+str(i),'isin':'US0000000001','currency':'USD'} for i in range(200)]}
        full['anzahl']=200
        self.source.write_text(json.dumps(full))
        p.publish(self.repo,self.source,self.now)
        partial={**full,'stand':'2026-10-17 11:00 UTC','anzahl':100,'kandidaten':full['kandidaten'][:100]}
        self.source.write_text(json.dumps(partial))
        with self.assertRaisesRegex(ValueError,'coverage regression'):
            p.publish(self.repo,self.source,self.now)
        # Reproduce the formerly allowed broken publication in local history.
        target=self.repo/p.TARGET
        target.write_text(json.dumps(partial))
        p.git(self.repo,'add','.')
        p.git(self.repo,'commit','-m','old partial export')
        saved=baseline([r['ticker'] for r in full['kandidaten']],snapshots(target),self.now)
        self.assertEqual(len(saved),200)
        self.assertEqual(saved['X199']['export_observed_at'],full['stand'])

    def test_stale_and_empty_rejected(self):
        with self.assertRaises(ValueError):
            p.publish(self.repo, self.source, self.now+dt.timedelta(days=2))
        self.source.write_text(json.dumps({'stand':'2026-10-17 11:00 UTC','anzahl':0,'kandidaten':[]}))
        with self.assertRaises(ValueError):
            p.publish(self.repo, self.source, self.now)

    def test_newer_published_export_is_preserved(self):
        newer = json.loads(self.source.read_text())
        newer['stand'] = '2026-10-17 11:30 UTC'
        f = self.other/p.TARGET
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(newer))
        p.git(self.other, 'add', '.')
        p.git(self.other, 'commit', '-m', 'newer export')
        p.git(self.other, 'push', 'origin', 'main')
        with self.assertRaisesRegex(RuntimeError, 'newer export'):
            p.publish(self.repo, self.source, self.now)
        self.assertEqual(json.loads((self.repo/p.TARGET).read_text())['stand'], newer['stand'])

    def test_concurrent_unrelated_commit_preserved(self):
        original = p.git
        advanced = False
        def racing(repo, *args, **kwargs):
            nonlocal advanced
            if args[0]=='push' and not advanced:
                advanced=True
                self.advance()
            return original(repo, *args, **kwargs)
        with patch.object(p, 'git', racing):
            self.assertEqual(p.publish(self.repo, self.source, self.now), 'published')
        self.assertTrue((self.repo/'other.txt').exists())

    # Laden ohne volle Historie (seit 29.12.2026, P99), wie in precompute-3tage.yml.
    def flach(self):
        for i in range(3):
            f = self.other/p.TARGET
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({'stand':f'2026-10-1{i+4} 11:00 UTC', 'anzahl':1, 'kandidaten':[{'ticker':'MSFT'}]}))
            p.git(self.other, 'add', '.')
            p.git(self.other, 'commit', '-m', f'stand {i}')
        p.git(self.other, 'push', 'origin', 'main')
        p.git(self.remote, 'config', 'uploadpack.allowFilter', 'true')
        ziel = self.root/'flach'
        subprocess.run(['git', 'clone', '--depth', '1', self.remote.as_uri(), str(ziel)], check=True, capture_output=True)
        self.configure(ziel)
        return ziel

    def test_flaches_laden_haelt_gleichzeitige_aenderungen_und_abgelehnten_push(self):
        repo = self.flach()
        self.advance()
        echt, erster = p.git, []
        def git(r, *a, check=True):
            if a[0] == 'push' and pathlib.Path(r) == repo and not erster:
                erster.append(1)
                (self.other/'spaet.txt').write_text('x')
                for b in (('add', '.'), ('commit', '-m', 'spaet'), ('push', 'origin', 'main')):
                    echt(self.other, *b)
            return echt(r, *a, check=check)
        with patch.object(p, 'git', git):
            self.assertEqual(p.publish(repo, self.source, self.now), 'published')
        dateien = p.git(self.remote, 'ls-tree', '-r', '--name-only', 'main').stdout.split()
        self.assertTrue({'other.txt', 'spaet.txt', p.TARGET} <= set(dateien))
        self.assertEqual(json.loads(p.git(self.remote, 'show', 'main:'+p.TARGET).stdout)['stand'], '2026-10-17 11:00 UTC')

    def test_nachgeladene_historie_liefert_fruehere_staende(self):
        from export_continuity import snapshots
        repo = self.flach()
        self.assertEqual(len(snapshots(repo/p.TARGET)), 2, 'flach: nur der aktuelle Stand (Datei und Commit)')
        p.git(repo, 'fetch', '--no-tags', '--filter=blob:none', '--shallow-since=2020-01-01', 'origin', 'main')
        self.assertEqual([d['stand'][:10] for d in snapshots(repo/p.TARGET)], ['2026-10-16', '2026-10-16', '2026-10-15', '2026-10-14'])

    def test_workflow_laedt_historie_des_exports(self):
        text = (pathlib.Path(p.__file__).resolve().parents[1]/'.github/workflows/precompute-3tage.yml').read_text(encoding='utf-8')
        self.assertNotIn('fetch-depth: 0', text)
        self.assertLess(text.index('--filter=blob:none --shallow-since='), text.index('run: python export_cf.py'))

    def test_conflicting_export_fails(self):
        original=p.git
        advanced=False
        def racing(repo,*args,**kwargs):
            nonlocal advanced
            if args[0]=='push' and not advanced:
                advanced=True
                self.advance(True)
            return original(repo,*args,**kwargs)
        with patch.object(p,'git',racing), self.assertRaisesRegex(RuntimeError,'conflict'):
            p.publish(self.repo,self.source,self.now)

    def test_push_failure_is_not_success(self):
        original=p.git
        def failing(repo,*args,**kwargs):
            if args[0]=='push': return subprocess.CompletedProcess([],1,'','rejected')
            return original(repo,*args,**kwargs)
        with patch.object(p,'git',failing),self.assertRaisesRegex(RuntimeError,'three attempts'):
            p.publish(self.repo,self.source,self.now)


    def test_roic_archiv_mitveroeffentlicht_nie_geloescht(self):
        # Seit 21.11.2026: daten/roic_archiv neben dem Export wird mit veroeffentlicht; vorhandene Dateien bleiben.
        alt = self.repo/p.ARCHIV/'NYSE_ALT.json'
        alt.parent.mkdir(parents=True, exist_ok=True)
        alt.write_text('{"alt":1}')
        p.git(self.repo, 'add', '.')
        p.git(self.repo, 'commit', '-m', 'alt')
        p.git(self.repo, 'push', 'origin', 'main')
        quelle = self.root/'export'/'roic_archiv'
        quelle.mkdir(parents=True)
        (quelle/'NYSE_MSFT.json').write_text('{"neu":1}')
        src = self.root/'export'/'cf_universum.json'
        src.write_text(self.source.read_text())
        self.assertEqual(p.publish(self.repo, src, self.now), 'published')
        self.assertEqual((self.repo/p.ARCHIV/'NYSE_MSFT.json').read_text(), '{"neu":1}')
        self.assertTrue(alt.exists())

    def test_roic_bestand_mitveroeffentlicht(self):
        # Seit 01.01.2027 (P125): ohne diese Datei gingen gelieferte Geschaeftsjahre nach jedem Lauf wieder verloren.
        ordner = self.root/'export'
        ordner.mkdir(parents=True)
        (ordner/'roic_bestand.json').write_text('{"neu":1}')
        src = ordner/'cf_universum.json'
        src.write_text(self.source.read_text())
        self.assertEqual(p.publish(self.repo, src, self.now), 'published')
        self.assertEqual(p.git(self.remote, 'show', 'main:'+p.BESTAND).stdout, '{"neu":1}')

    def test_risiko_vorwaerts_nur_hinzufuegen(self):
        # Seit 21.12.2026 (P22): Tagesstaende des Vorwaertstests; vorhandene Tage werden nie ersetzt oder geloescht.
        alt = self.repo/p.VORWAERTS/'2026-12-20.json.gz'
        alt.parent.mkdir(parents=True, exist_ok=True)
        alt.write_bytes(b'alt')
        p.git(self.repo, 'add', '.')
        p.git(self.repo, 'commit', '-m', 'alt')
        p.git(self.repo, 'push', 'origin', 'main')
        quelle = self.root/'export'/'risiko_vorwaerts'
        quelle.mkdir(parents=True)
        (quelle/'2026-12-20.json.gz').write_bytes(b'neu')
        (quelle/'2026-12-21.json.gz').write_bytes(b'heute')
        (quelle/'notiz.txt').write_text('nicht veroeffentlichen')
        src = self.root/'export'/'cf_universum.json'
        src.write_text(self.source.read_text())
        self.assertEqual(p.publish(self.repo, src, self.now), 'published')
        self.assertEqual(alt.read_bytes(), b'alt')
        self.assertEqual((self.repo/p.VORWAERTS/'2026-12-21.json.gz').read_bytes(), b'heute')
        self.assertFalse((self.repo/p.VORWAERTS/'notiz.txt').exists())

    def test_leerer_vorwaerts_ordner_stoert_nicht(self):
        (self.root/'export'/'risiko_vorwaerts').mkdir(parents=True)
        src = self.root/'export'/'cf_universum.json'
        src.write_text(self.source.read_text())
        self.assertEqual(p.publish(self.repo, src, self.now), 'published')
        self.assertFalse((self.repo/p.VORWAERTS).exists())

if __name__=='__main__': unittest.main()


