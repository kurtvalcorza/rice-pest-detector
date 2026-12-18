import 'dart:io';

// Flutter 3.50 moves Material to package:material_ui, but `flutter gen-l10n` still registers the framework's
// MaterialLocalizations, so switching now leaves Filipino without them (see analysis_options.yaml).
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

import 'app/app.dart';
import 'app/bootstrap.dart';
import 'app/model_catalog.dart';
import 'app/platform_services.dart';
import 'app/services.dart';
import 'inference/detector.dart';
import 'inference/model_check.dart';
import 'inference/onnx_detector.dart';
import 'model/model_registry.dart';
import 'model/model_store.dart';
import 'model/published_models.dart';
import 'storage/history.dart';
import 'storage/photo_scrub.dart';

const modelPinAsset = 'assets/model_pin.json';
const modelCatalogAsset = 'assets/model_catalog.json';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final docs = await getApplicationDocumentsDirectory();
  String sub(String name) => '${docs.path}${Platform.pathSeparator}$name';

  // The pin names one model file (URL, size, SHA-256) with its own threshold and kind (demo or
  // published). It is downloaded only when the user asks, and used only once verified. A developer can
  // still place a demo model by hand: demo/rice-pest.onnx plus demo/demo.json. Other models are imported
  // in Settings from a .onnx file and its manifest, or downloaded from the bundled catalogue, verified, and
  // kept in models/<id>/.
  final pin = ModelPin.fromJson(await rootBundle.loadString(modelPinAsset));
  final store = ModelStore(Directory(sub('model')));
  final demoStore = ModelStore(Directory(sub('demo')));
  final demoMeta = File(sub('demo${Platform.pathSeparator}demo.json'));
  // The published models Settings offers for download (fetched only when the user taps Download).
  final published = parsePublishedModels(await rootBundle.loadString(modelCatalogAsset));
  final registry = ModelRegistry(Directory(sub('models')),
      trusted: {for (final p in published) if (p.manifest.validated) p.manifest.sha256});
  final photos = ImagePickerSource(Directory(sub('photos')));
  final history = HistoryStore(Directory(sub('history')), photoDir: photos.photoDir);
  // Once: strip the metadata from photos kept before the app removed it on pick. A failure is logged per
  // file inside; anything else (the folder cannot be listed) only means the scrub runs again next start.
  try {
    await scrubStoredPhotos(photos.photoDir, File(sub('photos-scrubbed.json')));
  } on FileSystemException {
    // Start the app anyway: the share check still refuses any photo that has metadata.
  }
  final sharer = SharePlusSharer();

  Future<Detector> load(InstalledModel m) =>
      OnnxDetector.fromFile(m.path, modelId: m.label, modelSha256: m.sha256, modelRegistryId: m.registryId,
          inputSize: m.inputSize);
  Future<void> unload(Detector d) async {
    if (d is OnnxDetector) await d.close();
  }

  final catalog = LocalModelCatalog(
      registry: registry, pin: pin, store: store, demoStore: demoStore, demoMeta: demoMeta, load: load,
      unload: unload, check: (path, manifest) => checkModel(OnnxProbe(), path, manifest), published: published);
  final modelFiles = FileSelectorModelFiles();

  Future<AppServices> bootstrap() async {
    final choice = await chooseModel(
        pin: pin, store: store, demoStore: demoStore, demoMeta: demoMeta, registry: registry, load: load);
    // Wrapped so a model switch frees the old session only after any count still running on it.
    final loaded = choice.detector;
    final detector = loaded == null ? null : TrackedDetector(loaded);
    return AppServices(
      detector: detector,
      history: history,
      photos: photos,
      sharer: sharer,
      mode: choice.mode,
      threshold: choice.threshold,
      reviewBelow: choice.reviewBelow,
      activeModel: choice.active,
      models: catalog,
      modelFiles: modelFiles,
      release: detector == null
          ? null
          : () async {
              await detector.idle();
              await unload(detector.inner);
            },
      download: choice.canDownload
          ? ModelDownload(
              bytes: pin.bytes, label: pin.label, run: (cancel) async => store.download(pin, cancel: cancel))
          : null,
    );
  }

  runApp(RicePestApp(services: await bootstrap(), reload: bootstrap));
}
