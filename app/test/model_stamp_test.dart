// R32: the app installs or loads a model file only when its size and SHA-256 match the pin or manifest,
// and a failed install never replaces a good model. Covers ModelStore (the pin) and ModelRegistry
// (imported models). The registry hashes each model once per launch, the first time it lists it, and trusts
// no size-and-time stamp saved by an earlier launch (R32 fix). Each new ModelRegistry is a new launch.
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rice_pest_app/model/model_manifest.dart';
import 'package:rice_pest_app/model/model_registry.dart';
import 'package:rice_pest_app/model/model_store.dart';

final String sep = Platform.pathSeparator;

Map<String, dynamic> manifestFor(List<int> payload, {String id = 'stamp-m', String? sha, int? bytes}) => {
      'id': id, 'label': id.toUpperCase(), 'architecture': 'RF-DETR', 'base_model': 'Roboflow/rf-detr-medium',
      'licence': 'Apache-2.0', 'input_size': 576, 'threshold': 0.48, 'review_below': 0.63,
      'sha256': sha ?? sha256.convert(payload).toString(), 'bytes': bytes ?? payload.length,
      'outputs': ['logits', 'pred_boxes'], 'num_classes': 4,
      'validation': {'count_accuracy': 0.846, 'species_map50': 0.933, 'wsb30_mae': 9.56}, 'validated': false,
    };

Future<void> passes(String path, ModelManifest m) async {}

/// Same length as [b], different content.
List<int> flipped(List<int> b) => [for (final x in b) x ^ 0xff];

void main() {
  late Directory root;
  final good = utf8.encode('pretend onnx bytes, good model');
  final other = utf8.encode('pretend onnx bytes, next model!');

  setUp(() => root = Directory.systemTemp.createTempSync('model stamp '));
  tearDown(() => root.deleteSync(recursive: true));

  File write(String name, List<int> bytes) => File('${root.path}$sep$name')..writeAsBytesSync(bytes);

  group('ModelStore (pin)', () {
    ModelPin pinFor(List<int> b, {String? sha, int? bytes}) =>
        ModelPin('https://example.invalid/m.onnx', sha ?? sha256.convert(b).toString(), bytes ?? b.length);

    late ModelStore store;
    setUp(() => store = ModelStore(Directory('${root.path}${sep}store')));

    test('install refuses a file whose size differs from the pin, even when its SHA-256 matches', () async {
      final src = write('a.onnx', good);
      await expectLater(store.installFromFile(src, pinFor(good, bytes: good.length + 1)),
          throwsA(isA<ModelVerificationFailed>()));
      expect(store.modelFile.existsSync(), isFalse);
    });

    test('install refuses a file whose SHA-256 differs from the pin', () async {
      final src = write('a.onnx', flipped(good));
      await expectLater(store.installFromFile(src, pinFor(good)), throwsA(isA<ModelVerificationFailed>()));
      expect(store.modelFile.existsSync(), isFalse);
    });

    test('a failed install leaves the previous good model in place and no .part behind', () async {
      await store.installFromFile(write('a.onnx', good), pinFor(good));
      final otherPin = pinFor(other);
      await expectLater(store.installFromFile(write('b.onnx', flipped(other)), otherPin),
          throwsA(isA<ModelVerificationFailed>()));
      expect(store.modelFile.readAsBytesSync(), good);
      expect(await store.isInstalled(pinFor(good)), isTrue);
      expect(store.dir.listSync().where((e) => e.path.endsWith('.part')), isEmpty);
    });

    test('isInstalled re-hashes: a same-size swap with the mtime kept is not installed', () async {
      await store.installFromFile(write('a.onnx', good), pinFor(good));
      final f = store.modelFile;
      final mtime = f.lastModifiedSync();
      f.writeAsBytesSync(flipped(good));
      f.setLastModifiedSync(mtime);
      expect(await store.isInstalled(pinFor(good)), isFalse);
    });
  });

  group('ModelRegistry (imported models)', () {
    ModelRegistry registry() => ModelRegistry(Directory('${root.path}${sep}models'));

    Future<InstalledModel> import(List<int> bytes, Map<String, dynamic> manifest, {String name = 'm'}) =>
        registry().importModel(model: write('$name.onnx', bytes),
            manifest: write('$name.json', utf8.encode(jsonEncode(manifest))), check: passes);

    test('import refuses a size mismatch as sizeMismatch, before hashing', () async {
      await expectLater(import(good, manifestFor(good, bytes: good.length + 1)),
          throwsA(isA<ModelImportFailed>().having((e) => e.reason, 'reason', ImportFailure.sizeMismatch)));
      expect(await registry().list(), isEmpty);
    });

    // The order shows only when both checks would fail: a size-first check says sizeMismatch, a hash-first
    // check would say checksumMismatch. Size right with hash wrong, and size wrong with hash right, give the
    // same reason in either order, so they pin each check alone (above and below).
    test('import with both size and SHA-256 wrong is refused as sizeMismatch: the size is checked first', () async {
      await expectLater(import(flipped(good), manifestFor(good, bytes: good.length + 1)),
          throwsA(isA<ModelImportFailed>().having((e) => e.reason, 'reason', ImportFailure.sizeMismatch)));
      expect(await registry().list(), isEmpty);
    });

    test('import refuses a SHA-256 mismatch as checksumMismatch', () async {
      await expectLater(import(flipped(good), manifestFor(good)),
          throwsA(isA<ModelImportFailed>().having((e) => e.reason, 'reason', ImportFailure.checksumMismatch)));
      expect(await registry().list(), isEmpty);
    });

    test('a failed import leaves the installed model and the active choice untouched', () async {
      await import(good, manifestFor(good));
      await registry().setActive('stamp-m');
      await expectLater(import(flipped(other), manifestFor(other, id: 'next-m'), name: 'n'),
          throwsA(isA<ModelImportFailed>()));
      final listed = await registry().list();
      expect([for (final m in listed) m.id], ['stamp-m']);
      expect(File(listed.single.path).readAsBytesSync(), good);
      expect(await registry().activeId(), 'stamp-m');
    });

    test('a same-size swap with a new mtime is re-hashed and not loaded', () async {
      final m = await import(good, manifestFor(good));
      await registry().list(); // listed once before the swap
      final f = File(m.path);
      final mtime = f.lastModifiedSync();
      f.writeAsBytesSync(flipped(good));
      f.setLastModifiedSync(mtime.add(const Duration(seconds: 5)));
      expect(await registry().list(), isEmpty);
    });

    test('a different-size swap is not loaded', () async {
      final m = await import(good, manifestFor(good));
      final f = File(m.path);
      final mtime = f.lastModifiedSync();
      f.writeAsBytesSync([...good, 0]);
      f.setLastModifiedSync(mtime);
      expect(await registry().list(), isEmpty);
    });

    test('a same-size swap with the mtime restored is re-hashed and not loaded', () async {
      final m = await import(good, manifestFor(good));
      expect((await registry().list()).single.id, 'stamp-m');
      final f = File(m.path);
      final mtime = f.lastModifiedSync();
      f.writeAsBytesSync(flipped(good));
      f.setLastModifiedSync(mtime);
      expect(f.lastModifiedSync().millisecondsSinceEpoch, mtime.millisecondsSinceEpoch);
      expect(await registry().list(), isEmpty);
    });

    test('a same-size swap between two launches, size and mtime kept, is re-hashed and not loaded', () async {
      final m = await import(good, manifestFor(good));
      final first = registry();
      expect((await first.list()).single.id, 'stamp-m');
      final f = File(m.path);
      final mtime = f.lastModifiedSync();
      f.writeAsBytesSync(flipped(good));
      f.setLastModifiedSync(mtime);
      var hashes = 0;
      final next = ModelRegistry(first.root, hash: (f) {
        hashes++;
        return fileSha256(f);
      });
      expect(await next.list(), isEmpty);
      expect(hashes, 1);
    });

    test('listing twice in one launch hashes each model once', () async {
      await import(good, manifestFor(good));
      await import(other, manifestFor(other, id: 'next-m'), name: 'n');
      var hashes = 0;
      final launch = ModelRegistry(registry().root, hash: (f) {
        hashes++;
        return fileSha256(f);
      });
      expect([for (final m in await launch.list()) m.id], ['next-m', 'stamp-m']);
      expect([for (final m in await launch.list()) m.id], ['next-m', 'stamp-m']);
      expect(hashes, 2);
    });

    test('a model imported in this launch is not hashed again when listed', () async {
      var hashes = 0;
      final launch = ModelRegistry(Directory('${root.path}${sep}models'), hash: (f) {
        hashes++;
        return fileSha256(f);
      });
      await launch.importModel(model: write('m.onnx', good),
          manifest: write('m.json', utf8.encode(jsonEncode(manifestFor(good)))), check: passes);
      expect((await launch.list()).single.id, 'stamp-m');
      expect(hashes, 1);
    });

    test('deleting a model and importing other bytes under its id in one launch lists the new file', () async {
      final launch = registry();
      Future<void> importInto(List<int> bytes, String name) => launch.importModel(model: write('$name.onnx', bytes),
          manifest: write('$name.json', utf8.encode(jsonEncode(manifestFor(bytes)))), check: passes);
      await importInto(good, 'm');
      expect((await launch.list()).single.sha256, sha256.convert(good).toString());
      await launch.delete('stamp-m');
      await importInto(other, 'n');
      expect((await launch.list()).single.sha256, sha256.convert(other).toString());
    });
  });
}
