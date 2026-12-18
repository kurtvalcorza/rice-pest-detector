// Once, at start-up: strip the photos the app kept before it removed metadata on pick, by the same rule
// (photo_privacy.dart). A file that does not parse or cannot be read or written is left exactly as it
// was and logged, never deleted. A marker file records that the scrub ran, so it does not repeat.
import 'dart:convert';
import 'dart:developer' as developer;
import 'dart:io';

import 'photo_privacy.dart';

class ScrubReport {
  /// False when the marker showed the scrub had already run.
  bool ran = false;
  int stripped = 0, unchanged = 0, notStripped = 0, failed = 0;

  Map<String, Object> toJson() =>
      {'stripped': stripped, 'unchanged': unchanged, 'notStripped': notStripped, 'failed': failed};
}

Future<ScrubReport> scrubStoredPhotos(Directory photoDir, File marker) async {
  final report = ScrubReport();
  if (await marker.exists()) return report;
  report.ran = true;
  if (await photoDir.exists()) {
    await for (final entry in photoDir.list(followLinks: false)) {
      if (entry is! File) continue;
      final name = entry.uri.pathSegments.last;
      final tmp = File('${entry.path}.strip.tmp');
      try {
        final bytes = await entry.readAsBytes();
        final r = stripPhotoMetadata(bytes);
        if (!r.stripped) {
          report.notStripped++;
          developer.log('Photo metadata not removed (${r.reason}): $name', name: 'photos');
          continue;
        }
        if (isShareablePhoto(bytes)) {
          report.unchanged++;
          continue;
        }
        // Written beside the photo and renamed over it, so a failure never leaves a half-written photo.
        await tmp.writeAsBytes(r.bytes, flush: true);
        await tmp.rename(entry.path);
        report.stripped++;
      } on FileSystemException catch (e) {
        report.failed++;
        developer.log('Photo left as it was (${e.message}): $name', name: 'photos');
        try {
          if (await tmp.exists()) await tmp.delete();
        } on FileSystemException {
          // Only the temporary copy is at stake; the photo itself is unchanged.
        }
      }
    }
  }
  await marker.parent.create(recursive: true);
  await marker.writeAsString(jsonEncode({'scrubbedAt': DateTime.now().toUtc().toIso8601String(), ...report.toJson()}),
      flush: true);
  return report;
}
