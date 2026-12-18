import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

// Flutter 3.50 moves Material to package:material_ui, but `flutter gen-l10n` still registers the framework's
// MaterialLocalizations, so switching now leaves Filipino without them (see analysis_options.yaml).
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rice_pest_app/app/app.dart';
import 'package:rice_pest_app/app/services.dart';
import 'package:rice_pest_app/inference/detector.dart';
import 'package:rice_pest_app/inference/preprocess.dart';
import 'package:rice_pest_app/model/model_store.dart';
import 'package:rice_pest_app/storage/history.dart';
import 'package:rice_pest_app/storage/photo_privacy.dart';

import 'l10n_test.dart' show treatmentWords;
import 'photo_privacy_test.dart' show cameraJpeg;

final fixtures = jsonEncode({
  'onnx_sha256': 'abc123',
  'images': [
    {
      'file': 'trap-1.jpg', 'width': 640, 'height': 640,
      'detections': [
        {'class_id': 0, 'score': 0.91, 'box': [1, 2, 3, 4]},
        {'class_id': 1, 'score': 0.055, 'box': [1, 2, 3, 4]}, // counted, but low confidence (< 0.64)
        {'class_id': 2, 'score': 0.04, 'box': [1, 2, 3, 4]}, // exactly at threshold: counted
        {'class_id': 3, 'score': 0.03, 'box': [1, 2, 3, 4]}, // below threshold
      ],
    },
  ],
});

class FakePhotos implements PhotoSource {
  FakePhotos(this.next);
  PhotoRef? next;

  /// When set, the picker stays open until the test completes it.
  Completer<PhotoRef?>? pending;
  final discarded = <String?>[];
  @override
  Future<PhotoRef?> camera() async => pending == null ? next : pending!.future;
  @override
  Future<PhotoRef?> gallery() async => pending == null ? next : pending!.future;
  @override
  Future<void> discard(PhotoRef photo) async {
    discarded.add(photo.path);
    // Synchronous: real async file IO does not complete inside testWidgets' fake clock.
    final path = photo.path;
    if (path != null && File(path).existsSync()) File(path).deleteSync();
  }
}

class RecordingSharer implements Sharer {
  String? text;
  String? photoPath;
  int calls = 0;
  @override
  Future<void> share(String text, {String? photoPath}) async {
    calls++;
    this.text = text;
    this.photoPath = photoPath;
  }
}

class MemoryHistory implements History {
  final entries = <HistoryEntry>[];
  @override
  Future<List<HistoryEntry>> load() async => [...entries]..sort((a, b) => b.takenAt.compareTo(a.takenAt));
  @override
  Future<void> add(HistoryEntry e) async => entries.add(e);
  // Like HistoryStore, deleting an entry deletes its photo (synchronously: see FakePhotos.discard).
  @override
  Future<void> delete(String id) async {
    for (final e in entries.where((e) => e.id == id)) {
      _deletePhoto(e.photoPath);
    }
    entries.removeWhere((e) => e.id == id);
  }

  @override
  Future<void> clear() async {
    for (final e in entries) {
      _deletePhoto(e.photoPath);
    }
    entries.clear();
  }

  static void _deletePhoto(String? path) {
    if (path != null && File(path).existsSync()) File(path).deleteSync();
  }
}

class TooSmallDetector implements Detector {
  @override
  String get modelId => 'test';
  @override
  String? get modelSha256 => null;
  @override
  String? get modelRegistryId => null;
  @override
  Future<List<Never>> detect(PhotoRef photo) async => throw PhotoTooSmall(10, 10);
}

/// Fails the way a broken model session would.
class BrokenDetector implements Detector {
  @override
  String get modelId => 'broken';
  @override
  String? get modelSha256 => null;
  @override
  String? get modelRegistryId => null;
  @override
  Future<List<Never>> detect(PhotoRef photo) async => throw StateError('session closed');
}

/// Holds every count until [gate] completes, so a test can act while the count is running.
class GateDetector implements Detector {
  final gate = Completer<void>();
  @override
  String get modelId => 'gate';
  @override
  String? get modelSha256 => null;
  @override
  String? get modelRegistryId => null;
  @override
  Future<List<Never>> detect(PhotoRef photo) async {
    await gate.future;
    return const [];
  }
}

/// A private photo copy in a temporary folder, removed after the test.
File tempPhoto() {
  final dir = Directory.systemTemp.createTempSync('home-photo');
  addTearDown(() => dir.deleteSync(recursive: true));
  return File('${dir.path}${Platform.pathSeparator}trap-1.jpg')..writeAsBytesSync([0]);
}

Finder get settingsButton => find.widgetWithIcon(IconButton, Icons.settings_outlined);

AppServices services({Detector? detector, MemoryHistory? history, RecordingSharer? sharer, PhotoRef? photo,
        FakePhotos? photos, ModelMode mode = ModelMode.published, double threshold = 0.04}) =>
    AppServices(
      detector: mode == ModelMode.none ? null : detector ?? FakeDetector.fromJson(fixtures),
      history: history ?? MemoryHistory(),
      photos: photos ?? FakePhotos(photo ?? const PhotoRef('trap-1.jpg', '/photos/trap-1.jpg')),
      sharer: sharer ?? RecordingSharer(),
      mode: mode,
      threshold: threshold,
      now: () => DateTime(2026, 10, 16, 9, 30),
      newId: () => 'id-1',
    );

void main() {
  downloadTests();
  photoLifecycleTests();
  shareTests();
  historyDeleteTests();
  testWidgets('home shows the model notice and the photo buttons', (tester) async {
    await tester.pumpWidget(RicePestApp(services: services()));
    await tester.pumpAndSettle();
    expect(find.textContaining('Experimental model'), findsOneWidget);
    expect(find.text('Take a photo of the trap'), findsOneWidget);
    expect(find.text('Choose a photo'), findsOneWidget);
    expect(find.text('No counts yet.'), findsOneWidget);
  });

  testWidgets('with no model installed the app says so and cannot count', (tester) async {
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(history: history, mode: ModelMode.none)));
    await tester.pumpAndSettle();
    expect(find.textContaining('No model is installed'), findsOneWidget);
    expect(find.textContaining('Experimental model'), findsNothing);
    final camera = tester.widget<ButtonStyleButton>(
        find.ancestor(of: find.text('Take a photo of the trap'), matching: find.bySubtype<ButtonStyleButton>()));
    final gallery = tester.widget<ButtonStyleButton>(
        find.ancestor(of: find.text('Choose a photo'), matching: find.bySubtype<ButtonStyleButton>()));
    expect([camera.onPressed, gallery.onPressed], [null, null]);
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(history.entries, isEmpty);
  });

  testWidgets('a photo is counted, flagged for review, saved, and shown', (tester) async {
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(history: history)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(find.text('Rice black bug (atangya)'), findsOneWidget);
    expect(find.byKey(const Key('count-RBB')), findsOneWidget);
    expect(tester.widget<Text>(find.byKey(const Key('count-RBB'))).data, '2');
    expect(tester.widget<Text>(find.byKey(const Key('count-WSB'))).data, '1');
    expect(find.text('Please check this count against the photo'), findsOneWidget);
    expect(find.text('Some insects were hard to recognise.'), findsOneWidget);
    expect(find.text('Model fake:abc123 · threshold 0.04'), findsOneWidget);
    expect(find.textContaining('Experimental model'), findsOneWidget);
    expect(history.entries.single.counts, {'RBB': 2, 'WSB': 1});
    expect(history.entries.single.photoPath, '/photos/trap-1.jpg');
  });

  testWidgets('share sends a reviewable summary, with no treatment advice', (tester) async {
    final sharer = RecordingSharer();
    await tester.pumpWidget(RicePestApp(services: services(sharer: sharer)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Share the counts'));
    await settleShare(tester, sharer);
    expect(sharer.text, 'Trap photo 2026-10-16 09:30: rice black bug 2, white stemborer 1. '
        'Model fake:abc123, threshold 0.04. Counts are estimates; please review.');
    expect(sharer.photoPath, isNull, reason: '/photos/trap-1.jpg does not exist: the text goes alone');
    for (final w in treatmentWords) {
      expect(sharer.text!.toLowerCase().contains(w), isFalse, reason: w);
    }
  });

  testWidgets('Filipino locale shows Filipino text', (tester) async {
    await tester.pumpWidget(RicePestApp(services: services(), locale: const Locale('fil')));
    await tester.pumpAndSettle();
    expect(find.text('Kunan ng litrato ang bitag'), findsOneWidget);
    expect(find.text('Wala pang bilang.'), findsOneWidget);
  });

  testWidgets('a photo that is too small explains itself and saves nothing', (tester) async {
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(detector: TooSmallDetector(), history: history)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(find.text('This photo is too small. Take a closer photo of the trap.'), findsOneWidget);
    expect(history.entries, isEmpty);
  });

  testWidgets('past counts are listed newest first and open again', (tester) async {
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(history: history)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('2026-10-16 09:30'), findsOneWidget);
    await tester.tap(find.text('2026-10-16 09:30'));
    await tester.pumpAndSettle();
    expect(tester.widget<Text>(find.byKey(const Key('count-RBB'))).data, '2');
  });

  testWidgets('demo mode uses the real-weights notice and the demo threshold', (tester) async {
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(
        services: services(history: history, mode: ModelMode.demo, threshold: 0.03)));
    await tester.pumpAndSettle();
    expect(find.textContaining('No model is installed'), findsNothing);
    expect(find.textContaining('Demo'), findsOneWidget);
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(tester.widget<Text>(find.byKey(const Key('count-WSB'))).data, '2'); // 0.04 and 0.03 both counted
    expect(find.text('Model fake:abc123 · threshold 0.03'), findsOneWidget);
    expect(history.entries.single.threshold, 0.03);
  });
}
AppServices noModelWithDownload({required Future<void> Function(DownloadCancel cancel) run}) => AppServices(
      history: MemoryHistory(),
      photos: FakePhotos(const PhotoRef('trap-1.jpg', '/photos/trap-1.jpg')),
      sharer: RecordingSharer(),
      mode: ModelMode.none,
      download: ModelDownload(bytes: 171744970, label: 'r50-v5-demo', run: run),
    );

void downloadTests() {
  testWidgets('with a pinned model not yet installed, the app offers the download and its size', (tester) async {
    await tester.pumpWidget(RicePestApp(services: noModelWithDownload(run: (_) async {})));
    await tester.pumpAndSettle();
    expect(find.textContaining('No model is installed'), findsOneWidget);
    expect(find.text('Download the model (172 MB)'), findsOneWidget);
  });

  testWidgets('a successful download reloads the app into the pin\'s mode and threshold', (tester) async {
    var ran = false;
    await tester.pumpWidget(RicePestApp(
      services: noModelWithDownload(run: (_) async => ran = true),
      reload: () async => services(mode: ModelMode.demo, threshold: 0.04),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Download the model (172 MB)'));
    await tester.pumpAndSettle();
    expect(ran, isTrue);
    expect(find.textContaining('Demo'), findsOneWidget);
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(find.text('Model fake:abc123 · threshold 0.04'), findsOneWidget);
  });

  testWidgets('a failed or rejected download keeps the app in no-model mode and says so', (tester) async {
    await tester.pumpWidget(RicePestApp(
      services: noModelWithDownload(run: (_) async => throw ModelVerificationFailed('sha256 mismatch')),
      reload: () async => fail('must not reload after a failed download'),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Download the model (172 MB)'));
    await tester.pumpAndSettle();
    expect(find.text('The model download failed. Check the connection and try again.'), findsOneWidget);
    expect(find.textContaining('No model is installed'), findsOneWidget);
  });

  testWidgets('the home download can be cancelled, and nothing is installed', (tester) async {
    await tester.pumpWidget(RicePestApp(
      services: noModelWithDownload(run: (cancel) async {
        await cancel.whenCancelled;
        throw DownloadCancelled();
      }),
      reload: () async => fail('must not reload after a cancelled download'),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Download the model (172 MB)'));
    await tester.pump();
    expect(find.text('Downloading the model…'), findsOneWidget);
    await tester.tap(find.text('Cancel download'));
    await tester.pumpAndSettle();
    expect(find.text('Download cancelled. Nothing was installed.'), findsOneWidget);
    expect(find.text('Download the model (172 MB)'), findsOneWidget);
  });

  testWidgets('leaving the home screen stops its download', (tester) async {
    var stopped = false;
    await tester.pumpWidget(RicePestApp(services: noModelWithDownload(run: (cancel) async {
      await cancel.whenCancelled;
      stopped = true;
      throw DownloadCancelled();
    })));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Download the model (172 MB)'));
    await tester.pump();
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
    expect(stopped, isTrue);
  });
}

void photoLifecycleTests() {
  testWidgets('a counted photo is kept for its history entry', (tester) async {
    final copy = tempPhoto();
    final photos = FakePhotos(PhotoRef('trap-1.jpg', copy.path));
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(history: history, photos: photos)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(history.entries.single.photoPath, copy.path);
    expect(photos.discarded, isEmpty);
    expect(copy.existsSync(), isTrue);
  });

  testWidgets('a photo the model rejects is not kept: its private copy is deleted', (tester) async {
    final copy = tempPhoto();
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(
        detector: TooSmallDetector(), history: history, photo: PhotoRef('trap-1.jpg', copy.path))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(find.textContaining('too small'), findsOneWidget);
    expect(history.entries, isEmpty);
    expect(copy.existsSync(), isFalse);
  });

  testWidgets('a count that fails for another reason says so and keeps nothing', (tester) async {
    final copy = tempPhoto();
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(
        detector: BrokenDetector(), history: history, photo: PhotoRef('trap-1.jpg', copy.path))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(find.text('This photo could not be counted, and nothing was saved. Try again.'), findsOneWidget);
    expect(history.entries, isEmpty);
    expect(copy.existsSync(), isFalse);
    expect(find.text('Take a photo of the trap'), findsOneWidget, reason: 'the app is ready for the next photo');
  });

  testWidgets('a photo that arrives after the home screen has gone is deleted', (tester) async {
    final copy = tempPhoto();
    final photos = FakePhotos(PhotoRef('trap-1.jpg', copy.path))..pending = Completer<PhotoRef?>();
    final history = MemoryHistory();
    await tester.pumpWidget(RicePestApp(services: services(history: history, photos: photos)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pump();
    await tester.pumpWidget(const SizedBox());
    photos.pending!.complete(photos.next);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(history.entries, isEmpty);
    expect(copy.existsSync(), isFalse);
  });

  testWidgets('Settings cannot be opened while a count is running', (tester) async {
    final detector = GateDetector();
    await tester.pumpWidget(RicePestApp(services: services(detector: detector)));
    await tester.pumpAndSettle();
    expect(tester.widget<IconButton>(settingsButton).onPressed, isNotNull);
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pump();
    expect(find.text('Counting insects…'), findsOneWidget);
    expect(tester.widget<IconButton>(settingsButton).onPressed, isNull);
    detector.gate.complete();
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(tester.widget<IconButton>(settingsButton).onPressed, isNotNull);
  });
}

/// A kept photo with the given bytes in a temporary folder, removed after the test.
File keptPhoto(List<int> bytes, String name) {
  final dir = Directory.systemTemp.createTempSync('share-photo');
  addTearDown(() => dir.deleteSync(recursive: true));
  return File('${dir.path}${Platform.pathSeparator}$name')..writeAsBytesSync(bytes);
}

Future<RecordingSharer> countAndShare(WidgetTester tester, File photo) async {
  final sharer = RecordingSharer();
  await tester.pumpWidget(RicePestApp(
      services: services(sharer: sharer, photos: FakePhotos(PhotoRef('trap-1.jpg', photo.path)))));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Take a photo of the trap'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Share the counts'));
  await settleShare(tester, sharer);
  return sharer;
}

/// The share check runs on a background isolate, which only advances in real time: wait for it (up to
/// 10 s), then let the screen settle.
Future<void> settleShare(WidgetTester tester, RecordingSharer sharer) async {
  for (var i = 0; i < 500 && sharer.calls == 0; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await tester.pump();
  }
  await tester.pumpAndSettle();
}

FilledButton shareButton(WidgetTester tester) =>
    tester.widget<FilledButton>(find.ancestor(of: find.text('Share the counts'), matching: find.byWidgetPredicate((w) => w is FilledButton)));

void shareTests() {
  const summary = 'Trap photo 2026-10-16 09:30: rice black bug 2, white stemborer 1. '
      'Model fake:abc123, threshold 0.04. Counts are estimates; please review.';

  testWidgets('share attaches the photo when its metadata was removed', (tester) async {
    final photo = keptPhoto(stripPhotoMetadata(cameraJpeg(6).dirty).bytes, 'trap-1.jpg');
    final sharer = await countAndShare(tester, photo);
    expect(sharer.photoPath, photo.path);
    expect(sharer.text, summary);
  });

  for (final (what, bytes, name) in [
    ('a JPEG that still has its metadata', cameraJpeg(6).dirty, 'trap-1.jpg'),
    ('a format the app cannot strip', Uint8List.fromList('GIF89a....'.codeUnits), 'trap-1.gif'),
  ]) {
    testWidgets('share leaves out $what, and says why', (tester) async {
      final sharer = await countAndShare(tester, keptPhoto(bytes, name));
      expect(sharer.photoPath, isNull);
      expect(sharer.text, '$summary\nThe photo was left out because its metadata could not be removed.');
    });
  }

  testWidgets('the share check runs off the UI thread, and a second tap while it runs does nothing',
      (tester) async {
    final photo = keptPhoto(stripPhotoMetadata(cameraJpeg(6).dirty).bytes, 'trap-1.jpg');
    final sharer = RecordingSharer();
    await tester.pumpWidget(RicePestApp(
        services: services(sharer: sharer, photos: FakePhotos(PhotoRef('trap-1.jpg', photo.path)))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take a photo of the trap'));
    await tester.pumpAndSettle();
    expect(shareButton(tester).onPressed, isNotNull);
    await tester.tap(find.text('Share the counts'));
    await tester.pump();
    // The tap returned before the photo was read and compared: nothing is shared yet, and the button is off.
    expect(sharer.calls, 0, reason: 'the check did not run on the UI thread during the tap');
    expect(shareButton(tester).onPressed, isNull, reason: 'disabled while the check runs');
    await tester.tap(find.text('Share the counts'), warnIfMissed: false);
    await tester.pump();
    await settleShare(tester, sharer);
    for (var i = 0; i < 25; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
      await tester.pump(); // time for a second share, if the second tap had started one
    }
    expect(sharer.calls, 1, reason: 'two taps, one share');
    expect(sharer.photoPath, photo.path);
    expect(shareButton(tester).onPressed, isNotNull, reason: 'enabled again once shared');
  });
}

/// Two saved counts, each with its photo in a temporary folder.
({MemoryHistory history, File older, File newer}) twoCounts() {
  final dir = Directory.systemTemp.createTempSync('history-photo');
  addTearDown(() => dir.deleteSync(recursive: true));
  File photo(String name) => File('${dir.path}${Platform.pathSeparator}$name')..writeAsBytesSync([0]);
  final older = photo('trap-1.jpg'), newer = photo('trap-2.jpg');
  HistoryEntry e(String id, DateTime at, File f) => HistoryEntry(id: id, takenAt: at, photoPath: f.path,
      counts: {'RBB': 1, 'WSB': 0}, reasons: [], threshold: 0.04, modelId: 'fake');
  final history = MemoryHistory()
    ..entries.add(e('a', DateTime(2026, 10, 15, 8, 0), older))
    ..entries.add(e('b', DateTime(2026, 10, 16, 9, 30), newer));
  return (history: history, older: older, newer: newer);
}

void historyDeleteTests() {
  testWidgets('one count can be deleted from its screen, after a confirmation; cancel keeps it', (tester) async {
    final (:history, :older, :newer) = twoCounts();
    await tester.pumpWidget(RicePestApp(services: services(history: history)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('2026-10-16 09:30'));
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Delete this count'));
    await tester.pumpAndSettle();
    expect(find.text('Delete this count and its photo from this phone? This cannot be undone.'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(history.entries.map((e) => e.id), ['a', 'b']);
    expect(newer.existsSync(), isTrue);

    await tester.tap(find.byTooltip('Delete this count'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, 'Delete'));
    await tester.pumpAndSettle();
    expect(history.entries.map((e) => e.id), ['a']);
    expect(newer.existsSync(), isFalse);
    expect(older.existsSync(), isTrue);
    // Back on the home screen, which lists only the remaining count.
    expect(find.text('2026-10-16 09:30'), findsNothing);
    expect(find.text('2026-10-15 08:00'), findsOneWidget);
  });

  testWidgets('Settings clears all history and its photos, after a confirmation; cancel keeps everything',
      (tester) async {
    final (:history, :older, :newer) = twoCounts();
    await tester.pumpWidget(RicePestApp(services: services(history: history)));
    await tester.pumpAndSettle();
    await tester.tap(settingsButton);
    await tester.pumpAndSettle();

    await tester.scrollUntilVisible(find.text('Clear all history'), 100);
    await tester.tap(find.text('Clear all history'));
    await tester.pumpAndSettle();
    expect(find.text('Delete every past count from this phone? Their photos are deleted too. '
        'This cannot be undone.'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(history.entries, hasLength(2));
    expect([older.existsSync(), newer.existsSync()], [true, true]);

    await tester.tap(find.text('Clear all history'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete all'));
    await tester.pumpAndSettle();
    expect(history.entries, isEmpty);
    expect([older.existsSync(), newer.existsSync()], [false, false]);
    expect(find.text('All past counts and their photos were deleted.'), findsOneWidget);

    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('No counts yet.'), findsOneWidget);
  });
}
