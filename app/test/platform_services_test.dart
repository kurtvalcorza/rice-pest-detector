import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:image/image.dart' as img;
import 'package:image_picker/image_picker.dart';
import 'package:rice_pest_app/app/platform_services.dart';
import 'package:rice_pest_app/inference/decode.dart';
import 'package:rice_pest_app/inference/detector.dart';
import 'package:rice_pest_app/storage/photo_privacy.dart';

import 'photo_privacy_test.dart' show ascii, cameraJpeg, containsBytes, fakeText;

/// Returns one file as if the user had picked it, and records what the app asked the picker for.
class FakePicker extends ImagePicker {
  FakePicker(this.path);
  final String path;
  bool? requestedFullMetadata;
  @override
  Future<XFile?> pickImage({required ImageSource source, double? maxWidth, double? maxHeight, int? imageQuality,
      CameraDevice preferredCameraDevice = CameraDevice.rear, bool requestFullMetadata = true}) async {
    requestedFullMetadata = requestFullMetadata;
    return XFile(path, name: path.split(Platform.pathSeparator).last);
  }
}

void main() {
  late Directory root;
  setUp(() => root = Directory.systemTemp.createTempSync('photo source '));
  tearDown(() => root.deleteSync(recursive: true));

  test('discard deletes a copy in the app photo folder and nothing outside it', () async {
    final photos = Directory('${root.path}${Platform.pathSeparator}photos')..createSync();
    final source = ImagePickerSource(photos);
    final copy = File('${photos.path}${Platform.pathSeparator}trap-1.jpg')..writeAsBytesSync([0]);
    final original = File('${root.path}${Platform.pathSeparator}gallery.jpg')..writeAsBytesSync([0]);
    await source.discard(PhotoRef('trap-1.jpg', copy.path));
    await source.discard(PhotoRef('gallery.jpg', original.path));
    await source.discard(const PhotoRef('no-path.jpg'));
    expect(copy.existsSync(), isFalse);
    expect(original.existsSync(), isTrue, reason: 'a file the picker did not copy is never deleted');
  });

  test('the kept copy of a picked JPEG has no metadata but the orientation, and decodes the same', () async {
    final dirty = cameraJpeg(6).dirty;
    final picked = File('${root.path}${Platform.pathSeparator}IMG_0001.jpg')..writeAsBytesSync(dirty);
    final picker = FakePicker(picked.path);
    final source = ImagePickerSource(Directory('${root.path}${Platform.pathSeparator}photos'), picker: picker);
    final ref = (await source.gallery())!;
    expect(picker.requestedFullMetadata, isFalse);
    final kept = File(ref.path!).readAsBytesSync();
    for (final t in fakeText) {
      expect(containsBytes(kept, ascii(t)), isFalse, reason: '$t must not be kept');
    }
    expect(img.decodeJpgExif(kept)!.imageIfd.orientation, 6);
    expect(decodePhoto(kept).image.pixels, decodePhoto(dirty).image.pixels);
    expect(isShareablePhoto(kept), isTrue);
    expect(picked.readAsBytesSync(), dirty, reason: 'the gallery original is never changed');
  });

  test('a picked file the app cannot strip is kept as picked and is not shareable', () async {
    final gif = Uint8List.fromList(img.encodeGif(img.Image(width: 8, height: 8)));
    final picked = File('${root.path}${Platform.pathSeparator}anim.gif')..writeAsBytesSync(gif);
    final source = ImagePickerSource(Directory('${root.path}${Platform.pathSeparator}photos'),
        picker: FakePicker(picked.path));
    final ref = (await source.camera())!;
    expect(ref.path!.endsWith('.gif'), isTrue);
    final kept = File(ref.path!).readAsBytesSync();
    expect(kept, gif);
    expect(isShareablePhoto(kept), isFalse);
  });
}
