import 'dart:io';

import 'package:flutter/foundation.dart' show compute;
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

class ResultScreen extends StatefulWidget {
  const ResultScreen({super.key, required this.entry, required this.services});
  final HistoryEntry entry;
  final AppServices services;

  @override
  State<ResultScreen> createState() => _ResultScreenState();
}

class _ResultScreenState extends State<ResultScreen> {
  HistoryEntry get entry => widget.entry;
  AppServices get services => widget.services;

  /// True while the share check runs; the share button is disabled so one tap shares once.
  bool _sharing = false;

  /// Reads the kept photo and compares it with its stripped copy on a background isolate (a large photo
  /// would stall the UI thread), then opens the share sheet.
  Future<void> _share(String text, String leftOutText) async {
    setState(() => _sharing = true);
    try {
      final photo = await compute(sharedPhoto, entry.photoPath);
      await services.sharer.share(photo.leftOut ? '$text\n$leftOutText' : text, photoPath: photo.attach);
    } finally {
      if (mounted) setState(() => _sharing = false);
    }
  }

  /// Deletes this count and its photo after a confirmation, then returns to the list.
  Future<void> _delete(BuildContext context) async {
    final l = AppLocalizations.of(context);
    final navigator = Navigator.of(context);
    final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
              title: Text(l.deleteCount),
              content: Text(l.deleteCountConfirm),
              actions: [
                TextButton(onPressed: () => Navigator.of(c).pop(false), child: Text(l.cancel)),
                TextButton(onPressed: () => Navigator.of(c).pop(true), child: Text(l.deleteEntry)),
              ],
            ));
    if (ok != true) return;
    await services.history.delete(entry.id);
    navigator.pop();
  }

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
      appBar: AppBar(title: Text('${l.resultTitle} · ${formatTakenAt(entry.takenAt)}'), actions: [
        IconButton(tooltip: l.deleteCount, icon: const Icon(Icons.delete_outline), onPressed: () => _delete(context)),
      ]),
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
          onPressed: _sharing
              ? null
              : () {
                  final summary = l.shareSummary(formatTakenAt(entry.takenAt), entry.counts['RBB']!,
                      entry.counts['WSB']!, entry.modelDisplay, threshold);
                  // A count from a non-default model carries the banner wherever it goes.
                  final text = entry.notValidated ? '${l.notValidatedBanner} $summary' : summary;
                  _share(text, l.sharePhotoLeftOut);
                },
        ),
      ]),
    );
  }
}
