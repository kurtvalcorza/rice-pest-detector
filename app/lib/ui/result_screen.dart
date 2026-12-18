import 'dart:io';

// Flutter 3.50 moves Material to package:material_ui, but `flutter gen-l10n` still registers the framework's
// MaterialLocalizations, so switching now leaves Filipino without them (see analysis_options.yaml).
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../app/services.dart';
import '../counting/counting.dart';
import '../l10n/app_localizations.dart';
import '../storage/history.dart';
import '../storage/photo_privacy.dart';
import 'not_validated_banner.dart';

/// The photo to attach to a share: only a kept photo whose metadata has been removed (checked on the file
/// itself, so a photo that could not be stripped is never sent). Null when there is none to attach.
({String? attach, bool leftOut}) sharedPhoto(String? path) {
  if (path == null) return (attach: null, leftOut: false);
  final file = File(path);
  try {
    if (!file.existsSync()) return (attach: null, leftOut: false);
    return isShareablePhoto(file.readAsBytesSync()) ? (attach: path, leftOut: false) : (attach: null, leftOut: true);
  } on FileSystemException {
    return (attach: null, leftOut: true);
  }
}

class ResultScreen extends StatelessWidget {
  const ResultScreen({super.key, required this.entry, required this.services});
  final HistoryEntry entry;
  final AppServices services;

  @override
  Widget build(BuildContext context) {
    final l = AppLocalizations.of(context);
    final threshold = entry.threshold.toStringAsFixed(2);
    final names = {'RBB': l.speciesRBB, 'WSB': l.speciesWSB};
    final reasonText = {
      ReviewReason.lowConfidence.name: l.reviewLowConfidence,
      ReviewReason.crowded.name: l.reviewCrowded,
    };
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: Text('${l.resultTitle} · ${formatTakenAt(entry.takenAt)}')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        if (entry.notValidated) const NotValidatedBanner(),
        for (final code in speciesCodes)
          ListTile(
            title: Text(names[code]!),
            trailing: Text('${entry.counts[code]}', key: Key('count-$code'), style: text.headlineMedium),
          ),
        if (entry.reasons.isNotEmpty) ...[
          const SizedBox(height: 8),
          ListTile(
            leading: const Icon(Icons.flag_outlined),
            title: Text(l.needsReview),
            subtitle: Text([for (final r in entry.reasons) reasonText[r] ?? r].join('\n')),
          ),
        ],
        const SizedBox(height: 16),
        Text(l.modelNotice),
        const SizedBox(height: 8),
        Text(l.modelInfo(entry.modelDisplay, threshold), style: text.bodySmall),
        const SizedBox(height: 24),
        FilledButton.icon(
          icon: const Icon(Icons.share),
          label: Text(l.shareCounts),
          onPressed: () {
            final summary = l.shareSummary(formatTakenAt(entry.takenAt), entry.counts['RBB']!,
                entry.counts['WSB']!, entry.modelDisplay, threshold);
            // A count from a non-default model carries the banner wherever it goes.
            final text = entry.notValidated ? '${l.notValidatedBanner} $summary' : summary;
            final photo = sharedPhoto(entry.photoPath);
            services.sharer.share(photo.leftOut ? '$text\n${l.sharePhotoLeftOut}' : text, photoPath: photo.attach);
          },
        ),
      ]),
    );
  }
}
