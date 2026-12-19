// Removes location, device and date metadata from a photo before the app keeps or shares it, without
// touching the compressed image data: the model must see exactly the same upright pixels.
//
// JPEG: the segments a decoder needs are copied as they are (quantisation and Huffman tables, frame
// header, restart interval, the JFIF header and Adobe colour transform, and every scan through EOI), and
// so are the APP2 ICC_PROFILE chunks, all of them in order, so a shared photo keeps its colours (a profile
// can name its maker but holds no date, place or serial; the app's decoder does not apply it, so the model
// sees the same pixels). EXIF is replaced by a minimal block holding only the Orientation tag, which the
// decoder applies; XMP, IPTC (APP13), other APP2 data (MPF) and other APPn segments, comments and anything
// after EOI (maker trailers, embedded videos) are dropped. PNG: eXIf, tEXt, zTXt, iTXt and tIME
// (last-modified time) chunks are dropped (the app's PNG decoder does not read eXIf, so orientation is
// unaffected) and everything after IEND. Nothing is re-encoded.
//
// Any other format, or a file that does not parse, is returned as given and reported not stripped:
// the app keeps it so the count still works, but never attaches it to a share.
import 'dart:typed_data';

import 'package:image/image.dart' as img;

class StripResult {
  const StripResult(this.bytes, {required this.stripped, this.reason});

  /// The photo to keep: metadata removed when [stripped], otherwise the input unchanged.
  final Uint8List bytes;
  final bool stripped;

  /// Why the photo was not stripped (for the log); null when it was.
  final String? reason;
}

StripResult stripPhotoMetadata(Uint8List bytes) {
  try {
    if (_isJpeg(bytes)) return StripResult(_stripJpeg(bytes), stripped: true);
    if (_isPng(bytes)) return StripResult(_stripPng(bytes), stripped: true);
    return StripResult(bytes, stripped: false, reason: 'not a JPEG or PNG file');
  } on _Unstrippable catch (e) {
    return StripResult(bytes, stripped: false, reason: e.reason);
  } on RangeError {
    return StripResult(bytes, stripped: false, reason: 'file ends inside a segment');
  }
}

/// True when [bytes] can be shared as a photo: a JPEG or PNG that stripping would leave unchanged.
bool isShareablePhoto(Uint8List bytes) {
  final r = stripPhotoMetadata(bytes);
  if (!r.stripped || r.bytes.length != bytes.length) return false;
  for (var i = 0; i < bytes.length; i++) {
    if (r.bytes[i] != bytes[i]) return false;
  }
  return true;
}

class _Unstrippable implements Exception {
  _Unstrippable(this.reason);
  final String reason;
}

bool _isJpeg(Uint8List b) => b.length >= 4 && b[0] == 0xFF && b[1] == 0xD8 && b[2] == 0xFF;

const _pngSignature = [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A];
bool _isPng(Uint8List b) {
  if (b.length < 8) return false;
  for (var i = 0; i < 8; i++) {
    if (b[i] != _pngSignature[i]) return false;
  }
  return true;
}

bool _startsWith(Uint8List b, int offset, String prefix) {
  if (offset + prefix.length > b.length) return false;
  for (var i = 0; i < prefix.length; i++) {
    if (b[offset + i] != prefix.codeUnitAt(i)) return false;
  }
  return true;
}

/// A big-endian EXIF block with IFD0 holding the Orientation tag alone.
Uint8List _orientationOnlyApp1(int orientation) {
  final payload = Uint8List.fromList([
    ...'Exif'.codeUnits, 0, 0,
    0x4D, 0x4D, 0x00, 0x2A, 0, 0, 0, 8, // "MM", 42, IFD0 at offset 8
    0, 1, // one entry
    0x01, 0x12, 0, 3, 0, 0, 0, 1, orientation >> 8, orientation & 0xFF, 0, 0, // Orientation, SHORT, 1 value
    0, 0, 0, 0, // no next IFD
  ]);
  final n = payload.length + 2;
  return Uint8List.fromList([0xFF, 0xE1, n >> 8, n & 0xFF, ...payload]);
}

/// Markers outside the APPn/COM range that carry only what decoding needs; everything else between
/// segments (APPn, COM) is metadata and dropped, apart from the JFIF and Adobe headers and the ICC profile.
bool _keepAppSegment(int marker, Uint8List b, int payload) =>
    (marker == 0xE0 && _startsWith(b, payload, 'JFIF\x00')) || // APP0 JFIF (density, colour space)
    (marker == 0xE2 && _startsWith(b, payload, 'ICC_PROFILE\x00')) || // APP2 ICC profile chunk (colours)
    (marker == 0xEE && _startsWith(b, payload, 'Adobe')); // APP14 Adobe (colour transform)

Uint8List _stripJpeg(Uint8List b) {
  final exifSegments = <int>[];
  final out = BytesBuilder(copy: false)..add([0xFF, 0xD8]);
  var i = 2;
  var inScans = false;
  while (true) {
    if (i >= b.length) throw _Unstrippable('no end of image');
    if (!inScans) {
      if (b[i] != 0xFF) throw _Unstrippable('expected a marker');
      while (i < b.length && b[i] == 0xFF) {
        i++; // fill bytes
      }
      final marker = b[i++];
      if (marker == 0xD9 || marker == 0xD8 || (marker >= 0xD0 && marker <= 0xD7)) {
        throw _Unstrippable('unexpected marker before the image data');
      }
      if (marker == 0x01) {
        out.add([0xFF, marker]);
        continue;
      }
      final len = (b[i] << 8) | b[i + 1];
      if (len < 2 || i + len > b.length) throw _Unstrippable('bad segment length');
      final payload = i + 2;
      if (marker == 0xE1 && _startsWith(b, payload, 'Exif\x00\x00')) {
        exifSegments.add(out.length); // where the EXIF block goes, kept in its original place
      } else if ((marker >= 0xE0 && marker <= 0xEF) || marker == 0xFE) {
        if (_keepAppSegment(marker, b, payload)) out.add(Uint8List.sublistView(b, i - 2, i + len));
      } else {
        out.add(Uint8List.sublistView(b, i - 2, i + len));
        if (marker == 0xDA) inScans = true; // the scan's entropy-coded data follows
      }
      i += len;
      continue;
    }
    // Entropy-coded data: copied as it is up to the next marker that is not stuffing or a restart.
    final start = i;
    while (true) {
      if (i + 1 >= b.length) throw _Unstrippable('no end of image');
      if (b[i] == 0xFF) {
        final next = b[i + 1];
        if (next == 0x00 || (next >= 0xD0 && next <= 0xD7)) {
          i += 2;
          continue;
        }
        if (next == 0xFF) {
          i++;
          continue;
        }
        break;
      }
      i++;
    }
    out.add(Uint8List.sublistView(b, start, i));
    final marker = b[i + 1];
    if (marker == 0xD9) {
      out.add([0xFF, 0xD9]); // anything after EOI is not part of this image and is dropped
      break;
    }
    // Between scans (progressive JPEG): tables and the next scan header are kept; metadata is dropped.
    final len = (b[i + 2] << 8) | b[i + 3];
    if (len < 2 || i + 2 + len > b.length) throw _Unstrippable('bad segment length');
    final isMeta = (marker >= 0xE0 && marker <= 0xEF) || marker == 0xFE;
    if (!isMeta || _keepAppSegment(marker, b, i + 4)) out.add(Uint8List.sublistView(b, i, i + 2 + len));
    i += 2 + len;
  }
  var result = out.takeBytes();
  if (exifSegments.length > 1) throw _Unstrippable('more than one EXIF block');
  if (exifSegments.length == 1) {
    // The orientation as the image package reads it, which is what decodePhoto applies.
    final exif = img.decodeJpgExif(b);
    if (exif == null) throw _Unstrippable('unreadable EXIF block');
    final orientation = exif.imageIfd.orientation;
    if (orientation != null) {
      final at = exifSegments.single;
      result = Uint8List.fromList(
          [...result.sublist(0, at), ..._orientationOnlyApp1(orientation & 0xFFFF), ...result.sublist(at)]);
    }
  }
  return result;
}

const _pngDropped = {'eXIf', 'tEXt', 'zTXt', 'iTXt', 'tIME'};

Uint8List _stripPng(Uint8List b) {
  final out = BytesBuilder(copy: false)..add(Uint8List.sublistView(b, 0, 8));
  final view = ByteData.sublistView(b);
  var i = 8;
  var first = true;
  while (true) {
    if (i + 12 > b.length) throw _Unstrippable('no IEND chunk');
    final n = view.getUint32(i);
    if (i + 12 + n > b.length) throw _Unstrippable('bad chunk length');
    final type = String.fromCharCodes(b, i + 4, i + 8);
    if (first && type != 'IHDR') throw _Unstrippable('IHDR is not the first chunk');
    first = false;
    if (!_pngDropped.contains(type)) out.add(Uint8List.sublistView(b, i, i + 12 + n));
    i += 12 + n;
    if (type == 'IEND') return out.takeBytes();
  }
}
