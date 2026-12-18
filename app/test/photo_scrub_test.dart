import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:image/image.dart' as img;
import 'package:rice_pest_app/inference/decode.dart';
import 'package:rice_pest_app/storage/photo_privacy.dart';
import 'package:rice_pest_app/storage/photo_scrub.dart';

import 'photo_privacy_test.dart' show ascii, cameraJpeg, containsBytes;

void main() {
  late Directory root, photos;
  late File marker;
  String at(Directory d, String name) => '${d.path}${Platform.pathSeparator}$name';
  setUp(() {
    root = Directory.systemTemp.createTempSync('scrub ');
    photos = Directory(at(root, 'photos'))..createSync();
    marker = File(at(root, 'photos-scrubbed.json'));
  });
  tearDown(() => root.deleteSync(recursive: true));

  test('photos kept before the strip existed are stripped once; unreadable files are left as they were',
      () async {
    final dirty = cameraJpeg(6).dirty;
    final old = File(at(photos, 'trap-1.jpg'))..writeAsBytesSync(dirty);
    final clean = stripPhotoMetadata(dirty).bytes;
    final already = File(at(photos, 'trap-2.jpg'))..writeAsBytesSync(clean);
    final truncated = Uint8List.fromList(dirty.sublist(0, dirty.length ~/ 3));
    final broken = File(at(photos, 'trap-3.jpg'))..writeAsBytesSync(truncated);
    final gif = Uint8List.fromList(img.encodeGif(img.Image(width: 8, height: 8)));
    final other = File(at(photos, 'trap-4.gif'))..writeAsBytesSync(gif);

    final report = await scrubStoredPhotos(photos, marker);
    expect(report.ran, isTrue);
    expect([report.stripped, report.unchanged, report.notStripped, report.failed], [1, 1, 2, 0]);
    expect(old.readAsBytesSync(), clean);
    expect(containsBytes(old.readAsBytesSync(), ascii('FakeMake')), isFalse);
    expect(decodePhoto(old.readAsBytesSync()).image.pixels, decodePhoto(dirty).image.pixels);
    expect(already.readAsBytesSync(), clean);
    expect(broken.readAsBytesSync(), truncated, reason: 'a file that does not parse is never changed or deleted');
    expect(other.readAsBytesSync(), gif);
    expect(marker.existsSync(), isTrue);
    expect(photos.listSync().map((e) => e.uri.pathSegments.last).toSet(),
        {'trap-1.jpg', 'trap-2.jpg', 'trap-3.jpg', 'trap-4.gif'}, reason: 'no temporary file is left');
  });

  test('the scrub runs once: a second start changes nothing', () async {
    await scrubStoredPhotos(photos, marker);
    final dirty = cameraJpeg(3).dirty;
    final later = File(at(photos, 'trap-9.jpg'))..writeAsBytesSync(dirty);
    final again = await scrubStoredPhotos(photos, marker);
    expect(again.ran, isFalse);
    expect(later.readAsBytesSync(), dirty);
  });

  test('a file that cannot be read is counted as failed and left in place', () async {
    // Windows locks are mandatory, so another handle cannot read a locked file (elsewhere locks are advisory).
    final dirtyLocked = cameraJpeg(8).dirty;
    final locked = File(at(photos, 'trap-4.jpg'))..writeAsBytesSync(dirtyLocked);
    final handle = locked.openSync(mode: FileMode.append)..lockSync(FileLock.exclusive);
    final report = await scrubStoredPhotos(photos, marker);
    handle..unlockSync()..closeSync();
    expect(report.failed, 1);
    expect(locked.readAsBytesSync(), dirtyLocked);
  }, skip: Platform.isWindows ? false : 'needs mandatory file locks (Windows)');

  test('a folder entry that is not a file is left in place', () async {
    final odd = Directory(at(photos, 'trap-5.jpg'))..createSync();
    final dirty = cameraJpeg(1).dirty;
    final good = File(at(photos, 'trap-6.jpg'))..writeAsBytesSync(dirty);
    final report = await scrubStoredPhotos(photos, marker);
    expect(report.stripped, 1);
    expect(odd.existsSync(), isTrue);
    expect(isShareablePhoto(good.readAsBytesSync()), isTrue);
  });

  test('with no photo folder yet, the scrub records that it ran', () async {
    photos.deleteSync(recursive: true);
    final report = await scrubStoredPhotos(photos, marker);
    expect(report.ran, isTrue);
    expect(marker.existsSync(), isTrue);
  });
}
