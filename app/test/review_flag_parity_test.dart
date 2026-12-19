// The app's review flag against the shared golden fixture (R22). test/fixtures/review_flag_cases.json is
// written from the README's statement of the rule; tests/test_review_flag_fixture.py checks the PC's
// kaggle_driver.review_reason against the same file, so the phone and the PC flag the same photos.
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:rice_pest_app/counting/counting.dart';
import 'package:rice_pest_app/inference/postprocess.dart';

const reasonNames = {ReviewReason.lowConfidence: 'low_confidence', ReviewReason.crowded: 'crowded'};

void main() {
  final spec = jsonDecode(File('test/fixtures/review_flag_cases.json').readAsStringSync()) as Map<String, dynamic>;
  final cases = (spec['cases'] as List).cast<Map<String, dynamic>>();

  test('the app crowding limit is the fixture limit', () {
    expect(crowdedAbove, spec['crowded_above']);
    expect(cases.length, greaterThanOrEqualTo(10));
  });

  for (final c in cases) {
    test('review flag parity: ${c['name']}', () {
      final scores = [for (final s in c['scores'] as List) (s as num).toDouble()];
      final threshold = (c['threshold'] as num).toDouble();
      final p = countPhoto('fixture.jpg', [for (final s in scores) Detection(0, s, 0, 0, 1, 1)],
          threshold: threshold, reviewBelow: (c['review_below'] as num).toDouble());
      // Every fixture score is at or above its threshold, so all are counted, as on the PC side.
      expect(p.counts['RBB'], scores.length);
      expect([for (final r in p.reasons) reasonNames[r]], c['expected']);
      expect(p.needsReview, (c['expected'] as List).isNotEmpty);
    });
  }
}
