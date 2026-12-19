// The metadata strip: location, device and date metadata go, the orientation tag and the compressed image
// data stay byte-for-byte, so the model sees the same upright pixels. Fixtures are synthetic: flat colour
// quadrants with fake camera, serial and GPS fields, built here.
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:image/image.dart' as img;
import 'package:rice_pest_app/inference/decode.dart';
import 'package:rice_pest_app/storage/photo_privacy.dart';

import 'decode_test.dart' show quadrantRgb;

/// Fake values written into the fixtures; none may survive the strip.
const fakeText = ['FakeMake', 'FakeModel-X1', 'FAKESERIAL0001', '2026:01:02 03:04:05', 'FAKEDATUM',
    'FAKEXMP', 'FAKEIPTC', 'FAKECOMMENT', 'FAKEMPF', 'FAKETRAILER', 'FAKETEXT', 'FAKEITXT', 'FAKEZTXT'];

Uint8List ascii(String s) => Uint8List.fromList(latin1.encode(s));

Uint8List segment(int marker, List<int> payload) {
  final n = payload.length + 2;
  return Uint8List.fromList([0xFF, marker, n >> 8, n & 0xFF, ...payload]);
}

bool containsBytes(List<int> hay, List<int> needle) {
  outer:
  for (var i = 0; i + needle.length <= hay.length; i++) {
    for (var j = 0; j < needle.length; j++) {
      if (hay[i + j] != needle[j]) continue outer;
    }
    return true;
  }
  return false;
}

int indexOfBytes(List<int> hay, List<int> needle) {
  outer:
  for (var i = 0; i + needle.length <= hay.length; i++) {
    for (var j = 0; j < needle.length; j++) {
      if (hay[i + j] != needle[j]) continue outer;
    }
    return i;
  }
  return -1;
}

/// The camera's JPEG as encoded, and the same file with XMP, IPTC, a comment, an ICC profile, MPF data
/// and a trailer added, as phone cameras write them. The ICC profile is the one segment that stays.
final iccChunk = segment(0xE2, ascii('ICC_PROFILE\x00\x01\x01PROFILEDATA'));

({Uint8List encoded, Uint8List dirty}) cameraJpeg(int orientation) {
  final rgb = quadrantRgb();
  final im = img.Image.fromBytes(width: rgb.width, height: rgb.height, bytes: rgb.pixels.buffer,
      numChannels: 3, order: img.ChannelOrder.rgb);
  im.exif.imageIfd.orientation = orientation;
  im.exif.imageIfd.make = 'FakeMake';
  im.exif.imageIfd.model = 'FakeModel-X1';
  im.exif.imageIfd['DateTime'] = '2026:01:02 03:04:05';
  im.exif.exifIfd['DateTimeOriginal'] = '2026:01:02 03:04:05';
  im.exif.exifIfd['BodySerialNumber'] = 'FAKESERIAL0001';
  im.exif.gpsIfd[0x0001] = img.IfdValueAscii('N'); // GPSLatitudeRef
  im.exif.gpsIfd[0x0002] = img.IfdValueRational(14, 1); // GPSLatitude
  im.exif.gpsIfd[0x0012] = img.IfdValueAscii('FAKEDATUM'); // GPSMapDatum
  final encoded = img.encodeJpg(im, quality: 95);
  final dirty = BytesBuilder()
    ..add(encoded.sublist(0, 2))
    ..add(segment(0xE1, ascii('http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta>FAKEXMP</x:xmpmeta>')))
    ..add(segment(0xED, ascii('Photoshop 3.0\x008BIM\x04\x04FAKEIPTC')))
    ..add(segment(0xFE, ascii('FAKECOMMENT')))
    ..add(iccChunk)
    ..add(segment(0xE2, ascii('MPF\x00FAKEMPF')))
    ..add(encoded.sublist(2))
    ..add(ascii('FAKETRAILER'));
  return (encoded: encoded, dirty: dirty.toBytes());
}

int _crc32(List<int> bytes) {
  var c = 0xFFFFFFFF;
  for (final b in bytes) {
    c ^= b;
    for (var k = 0; k < 8; k++) {
      c = (c & 1) != 0 ? 0xEDB88320 ^ (c >> 1) : c >> 1;
    }
  }
  return c ^ 0xFFFFFFFF;
}

Uint8List pngChunk(String type, List<int> data) {
  final body = [...ascii(type), ...data];
  final out = ByteData(12 + data.length)..setUint32(0, data.length);
  final bytes = out.buffer.asUint8List()..setRange(4, 8 + data.length, body);
  ByteData.sublistView(bytes).setUint32(8 + data.length, _crc32(body));
  return bytes;
}

/// Chunk types in file order.
List<String> pngChunks(Uint8List png) {
  final types = <String>[];
  var i = 8;
  while (i + 8 <= png.length) {
    final n = ByteData.sublistView(png).getUint32(i);
    types.add(latin1.decode(png.sublist(i + 4, i + 8)));
    i += 12 + n;
  }
  return types;
}

Uint8List pngData(Uint8List png, String type) {
  final out = BytesBuilder();
  var i = 8;
  while (i + 8 <= png.length) {
    final n = ByteData.sublistView(png).getUint32(i);
    if (latin1.decode(png.sublist(i + 4, i + 8)) == type) out.add(png.sublist(i + 8, i + 8 + n));
    i += 12 + n;
  }
  return out.toBytes();
}

Uint8List dirtyPng() {
  final rgb = quadrantRgb();
  final im = img.Image.fromBytes(width: rgb.width, height: rgb.height, bytes: rgb.pixels.buffer,
      numChannels: 3, order: img.ChannelOrder.rgb);
  final png = img.encodePng(im);
  // A minimal big-endian TIFF with Make, as an eXIf chunk carries it.
  final tiff = [0x4D, 0x4D, 0, 42, 0, 0, 0, 8, 0, 1, 0x01, 0x0F, 0, 2, 0, 0, 0, 9, 0, 0, 0, 26, 0, 0, 0, 0,
      ...ascii('FakeMake\x00')];
  return Uint8List.fromList([
    ...png.sublist(0, 33), // signature + IHDR
    ...pngChunk('eXIf', tiff),
    ...pngChunk('tEXt', ascii('Comment\x00FAKETEXT')),
    ...pngChunk('iTXt', ascii('Comment\x00\x00\x00\x00\x00FAKEITXT')),
    ...pngChunk('zTXt', ascii('Comment\x00\x00FAKEZTXT')), // not valid zlib: never decoded, only dropped
    ...pngChunk('tIME', [0x07, 0xEA, 1, 2, 3, 4, 5]), // last modified 2026-01-02 03:04:05
    ...png.sublist(33),
  ]);
}

void main() {
  group('JPEG', () {
    for (var o = 1; o <= 8; o++) {
      test('orientation $o: metadata gone, orientation kept, image data and pixels unchanged', () {
        final (:encoded, :dirty) = cameraJpeg(o);
        final before = img.decodeJpgExif(dirty)!;
        expect(before.gpsIfd.data, isNotEmpty, reason: 'the fixture carries GPS');
        for (final t in fakeText.where((t) => !t.contains('TXT') && t != 'FAKETEXT')) {
          expect(containsBytes(dirty, ascii(t)), isTrue, reason: 'fixture carries $t');
        }

        final r = stripPhotoMetadata(dirty);
        expect(r.stripped, isTrue);
        for (final t in fakeText) {
          expect(containsBytes(r.bytes, ascii(t)), isFalse, reason: '$t must be gone');
        }
        final after = img.decodeJpgExif(r.bytes)!;
        expect(after.imageIfd.orientation, o);
        expect(after.gpsIfd.data, isEmpty);
        expect(after.exifIfd.data, isEmpty);
        expect([after.imageIfd.make, after.imageIfd.model], [null, null]);
        expect(after.imageIfd.keys, [0x0112], reason: 'only the orientation tag is left');
        expect(containsBytes(r.bytes, ascii('http://ns.adobe.com/xap')), isFalse, reason: 'no XMP');
        expect(containsBytes(r.bytes, [0xFF, 0xED]), isFalse, reason: 'no APP13 (IPTC)');
        expect(containsBytes(r.bytes, iccChunk), isTrue, reason: 'the ICC profile is kept');

        // The entropy-coded data, from SOS to EOI, is byte-identical: nothing was re-encoded.
        final sosIn = indexOfBytes(encoded, [0xFF, 0xDA]), sosOut = indexOfBytes(r.bytes, [0xFF, 0xDA]);
        expect(r.bytes.sublist(sosOut), encoded.sublist(sosIn));

        // The app's own decode path gives the same upright pixels and orientation.
        final a = decodePhoto(dirty), b = decodePhoto(r.bytes);
        expect(b.orientationTag, a.orientationTag);
        expect([b.image.width, b.image.height], [a.image.width, a.image.height]);
        expect(b.image.pixels, a.image.pixels);
      });
    }

    test('a JPEG without EXIF stays without EXIF, image data unchanged', () {
      final rgb = quadrantRgb();
      final im = img.Image.fromBytes(width: rgb.width, height: rgb.height, bytes: rgb.pixels.buffer,
          numChannels: 3, order: img.ChannelOrder.rgb);
      final plain = img.encodeJpg(im, quality: 90);
      final r = stripPhotoMetadata(Uint8List.fromList([...plain.sublist(0, 2),
          ...segment(0xFE, ascii('FAKECOMMENT')), ...plain.sublist(2)]));
      expect(r.stripped, isTrue);
      expect(img.decodeJpgExif(r.bytes)?.imageIfd.orientation, isNull);
      expect(decodePhoto(r.bytes).image.pixels, decodePhoto(plain).image.pixels);
    });

    test('stripping twice changes nothing, and only a stripped file is shareable', () {
      final dirty = cameraJpeg(6).dirty;
      final once = stripPhotoMetadata(dirty).bytes;
      expect(stripPhotoMetadata(once).bytes, once);
      expect(isShareablePhoto(once), isTrue);
      expect(isShareablePhoto(dirty), isFalse);
    });

    test('a 2-chunk ICC profile is kept byte for byte and in order; image data and pixels unchanged', () {
      final encoded = cameraJpeg(1).encoded;
      final c1 = segment(0xE2, [...ascii('ICC_PROFILE\x00'), 1, 2, ...List.generate(300, (i) => i & 0xFF)]);
      final c2 = segment(0xE2, [...ascii('ICC_PROFILE\x00'), 2, 2, ...List.generate(200, (i) => 255 - (i & 0xFF))]);
      final withIcc = Uint8List.fromList([...encoded.sublist(0, 2), ...c1,
          ...segment(0xFE, ascii('FAKECOMMENT')), ...c2, ...encoded.sublist(2)]);
      final r = stripPhotoMetadata(withIcc);
      expect(r.stripped, isTrue);
      final at1 = indexOfBytes(r.bytes, c1), at2 = indexOfBytes(r.bytes, c2);
      expect([at1 >= 0, at2 >= 0], [true, true], reason: 'both chunks kept byte for byte');
      expect(at1 < at2, isTrue, reason: 'chunks keep their order');
      expect(containsBytes(r.bytes, ascii('FAKECOMMENT')), isFalse);
      final sosIn = indexOfBytes(withIcc, [0xFF, 0xDA]), sosOut = indexOfBytes(r.bytes, [0xFF, 0xDA]);
      expect(r.bytes.sublist(sosOut), withIcc.sublist(sosIn));
      expect(decodePhoto(r.bytes).image.pixels, decodePhoto(encoded).image.pixels);
      expect(isShareablePhoto(r.bytes), isTrue);
    });

    test('a truncated JPEG is reported not stripped and returned as given', () {
      final dirty = cameraJpeg(1).dirty;
      final cut = dirty.sublist(0, dirty.length ~/ 3);
      final r = stripPhotoMetadata(cut);
      expect(r.stripped, isFalse);
      expect(r.bytes, cut);
      expect(isShareablePhoto(cut), isFalse);
    });
  });

  group('PNG', () {
    test('eXIf, tEXt, zTXt, iTXt and tIME chunks are removed; IDAT and pixels unchanged', () {
      final dirty = dirtyPng();
      expect(pngChunks(dirty), containsAll(['eXIf', 'tEXt', 'iTXt', 'zTXt', 'tIME']));
      final r = stripPhotoMetadata(dirty);
      expect(r.stripped, isTrue);
      expect(pngChunks(r.bytes), isNot(anyOf(contains('eXIf'), contains('tEXt'), contains('iTXt'), contains('zTXt'), contains('tIME'))));
      expect(pngChunks(r.bytes), ['IHDR', 'IDAT', 'IEND']);
      expect(pngData(r.bytes, 'IDAT'), pngData(dirty, 'IDAT'));
      for (final t in fakeText) {
        expect(containsBytes(r.bytes, ascii(t)), isFalse, reason: '$t must be gone');
      }
      final a = decodePhoto(dirty), b = decodePhoto(r.bytes);
      expect([b.orientationTag, b.image.width, b.image.height], [a.orientationTag, a.image.width, a.image.height]);
      expect(b.image.pixels, a.image.pixels);
      expect(isShareablePhoto(r.bytes), isTrue);
      expect(isShareablePhoto(dirty), isFalse);
    });
  });

  test('a format the app cannot strip is reported not stripped and returned as given', () {
    final gif = img.encodeGif(img.Image(width: 8, height: 8));
    for (final bytes in [gif, Uint8List.fromList([1, 2, 3, 4, 5])]) {
      final r = stripPhotoMetadata(bytes);
      expect(r.stripped, isFalse);
      expect(r.bytes, bytes);
      expect(r.reason, isNotNull);
      expect(isShareablePhoto(bytes), isFalse);
    }
  });
}
