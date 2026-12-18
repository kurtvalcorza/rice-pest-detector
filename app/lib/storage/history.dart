// Count history kept in app-private storage as one JSON file (photos stay on the phone).
// JSON rather than SQLite: one user's history is tens to hundreds of entries, and this needs no
// native plugin and is testable on the host. Writes go through a .tmp file and a rename.
import 'dart:convert';
import 'dart:io';

class HistoryEntry {
  HistoryEntry({required this.id, required this.takenAt, required this.photoPath, required this.counts,
      required this.reasons, required this.threshold, required this.modelId, this.modelSha256,
      this.modelRegistryId, this.notValidated = false});

  factory HistoryEntry.fromJson(Map<String, dynamic> j) => HistoryEntry(
        id: j['id'] as String,
        takenAt: DateTime.parse(j['takenAt'] as String),
        photoPath: j['photoPath'] as String?,
        counts: (j['counts'] as Map<String, dynamic>).map((k, v) => MapEntry(k, v as int)),
        reasons: (j['reasons'] as List).cast<String>(),
        threshold: (j['threshold'] as num).toDouble(),
        modelId: j['modelId'] as String,
        modelSha256: j['modelSha256'] as String?,
        modelRegistryId: j['modelRegistryId'] as String?,
        notValidated: j['notValidated'] as bool? ?? false,
      );

  final String id;
  final DateTime takenAt;
  final String? photoPath;
  final Map<String, int> counts;
  final List<String> reasons;
  final double threshold;

  /// The model's display label (the JSON key predates [modelSha256] and keeps its name).
  final String modelId;

  /// SHA-256 of the model file that made the count, and its registry id. Null in entries written before
  /// they were recorded (and, for the registry id, for models outside the registry): unknown, not guessed.
  final String? modelSha256;
  final String? modelRegistryId;

  /// The label, with the first 12 hex digits of [modelSha256] when known, so two models that share a
  /// label can be told apart on the result and in what is shared.
  String get modelDisplay {
    final sha = modelSha256;
    return sha == null || sha.length < 12 ? modelId : '$modelId (${sha.substring(0, 12)})';
  }

  /// Counted with a model that is not the default: the result and anything shared carry the
  /// "Demo model, not validated" banner. Entries written before this field read as false.
  final bool notValidated;

  Map<String, dynamic> toJson() => {
        'id': id, 'takenAt': takenAt.toUtc().toIso8601String(), 'photoPath': photoPath,
        'counts': counts, 'reasons': reasons, 'threshold': threshold, 'modelId': modelId,
        'modelSha256': modelSha256, 'modelRegistryId': modelRegistryId,
        'notValidated': notValidated,
      };
}

abstract class History {
  Future<List<HistoryEntry>> load();
  Future<void> add(HistoryEntry entry);
  /// Removes the entry and its photo file.
  Future<void> delete(String id);

  /// Removes every entry, every entry's photo file and every other photo the app kept.
  Future<void> clear();
}

class HistoryStore implements History {
  HistoryStore(this.dir, {this.photoDir});
  final Directory dir;

  /// The folder the app keeps picked photos in. [clear] also deletes the files there that no entry uses
  /// (copies left by a failed discard or a crash). Null: only the entries' own photos are deleted.
  final Directory? photoDir;

  File get _file => File('${dir.path}${Platform.pathSeparator}history.json');

  @override
  Future<List<HistoryEntry>> load() async {
    if (!await _file.exists()) return [];
    try {
      final data = jsonDecode(await _file.readAsString()) as List;
      final entries = [for (final e in data) HistoryEntry.fromJson(e as Map<String, dynamic>)];
      return entries..sort((a, b) => b.takenAt.compareTo(a.takenAt));
    } on FormatException {
      await _file.rename('${_file.path}.corrupt'); // keep it for support; start a fresh history
      return [];
    } on TypeError {
      await _file.rename('${_file.path}.corrupt');
      return [];
    }
  }

  @override
  Future<void> add(HistoryEntry entry) async => _save([entry, ...await load()]);

  @override
  Future<void> delete(String id) async {
    final all = await load();
    for (final e in all.where((e) => e.id == id)) {
      final p = e.photoPath;
      if (p != null && await File(p).exists()) await File(p).delete();
    }
    await _save([for (final e in all) if (e.id != id) e]);
  }

  /// The empty history is written first (atomically, like every save), then the photos are deleted: each
  /// entry's photo, and every regular file directly in [photoDir], since no entry is left to use one.
  /// Subfolders and links are left alone and links are never followed. A photo that cannot be deleted
  /// stays in app-private storage only.
  @override
  Future<void> clear() async {
    final all = await load();
    await _save(const []);
    Future<void> remove(File f) async {
      try {
        if (await f.exists()) await f.delete();
      } on FileSystemException {
        // Best effort, as for a discarded copy.
      }
    }

    for (final e in all) {
      final p = e.photoPath;
      if (p != null) await remove(File(p));
    }
    final photos = photoDir;
    if (photos == null || !await photos.exists()) return;
    final own = {_file.absolute.path, File('${_file.path}.tmp').absolute.path};
    try {
      await for (final f in photos.list(followLinks: false)) {
        // With followLinks false a link is listed as a Link, never as a File.
        if (f is File && !own.contains(f.absolute.path)) await remove(f);
      }
    } on FileSystemException {
      // The folder could not be listed: the entries' photos are already gone.
    }
  }

  Future<void> _save(List<HistoryEntry> entries) async {
    await dir.create(recursive: true);
    final tmp = File('${_file.path}.tmp');
    await tmp.writeAsString(jsonEncode([for (final e in entries) e.toJson()]), flush: true);
    await tmp.rename(_file.path);
  }
}
