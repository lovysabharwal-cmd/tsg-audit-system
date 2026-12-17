import 'dart:convert';

/// Questionnaire structures parsed from the audit package returned by the API.
class Question {
  final Map<String, dynamic> raw;
  Question(this.raw);
  String get id => raw['id'];
  String get code => raw['code'];
  String get text => raw['text'];
  String? get helpText => raw['help_text'];
  String get type => raw['type'];
  bool get mandatory => raw['is_mandatory'] == true;
  bool get allowNa => raw['allow_na'] == true;
  bool get critical => raw['is_critical'] == true;
  Map<String, dynamic> get config => Map<String, dynamic>.from(raw['config'] ?? {});
  Map<String, dynamic> get evidence => Map<String, dynamic>.from(raw['evidence'] ?? {});
  Map<String, dynamic> get passCondition => Map<String, dynamic>.from(raw['pass_condition'] ?? {});
  List<Map<String, dynamic>> get options =>
      ((config['options'] ?? []) as List).map((e) => Map<String, dynamic>.from(e)).toList();
  bool get isPhotoType => type == 'photo' || type == 'multi_photo';
  bool get isVoiceType => type == 'voice';
  bool get isEvidenceOnly => isPhotoType || isVoiceType;
  bool get photoRequired => evidence['photo_required'] == true || isPhotoType;
  bool get photoOnFail => evidence['photo_on_fail'] == true;
  bool get voiceRequired => evidence['voice_required'] == true || isVoiceType;
  bool get remarksRequired => evidence['remarks_required'] == true;
  bool get cameraOnly => evidence['camera_only'] == true;
  int get minPhotos => (evidence['min_photos'] as num?)?.toInt() ?? (photoRequired ? 1 : 0);
  int? get maxPhotos => (evidence['max_photos'] as num?)?.toInt();
}

class Section {
  final Map<String, dynamic> raw;
  late final List<Question> questions =
      ((raw['questions'] ?? []) as List).map((q) => Question(Map<String, dynamic>.from(q))).toList();
  Section(this.raw);
  String get id => raw['id'];
  String get title => raw['title'];
  String? get description => raw['description'];
}

class AuditPackage {
  final Map<String, dynamic> raw;
  AuditPackage(this.raw);
  factory AuditPackage.fromJson(String s) => AuditPackage(Map<String, dynamic>.from(jsonDecode(s)));
  Map<String, dynamic> get card => Map<String, dynamic>.from(raw['audit']);
  Map<String, dynamic> get template => Map<String, dynamic>.from(raw['template']);
  Map<String, dynamic> get settings => Map<String, dynamic>.from(template['settings'] ?? {});
  Map<String, dynamic> get location => Map<String, dynamic>.from(raw['location']);
  Map<String, dynamic> get client => Map<String, dynamic>.from(raw['client'] ?? {});
  String get instructions => raw['instructions'] ?? '';
  String? get returnComment => raw['return_comment'];
  late final List<Section> sections =
      ((template['sections'] ?? []) as List).map((s) => Section(Map<String, dynamic>.from(s))).toList();
  Iterable<Question> get allQuestions => sections.expand((s) => s.questions);
  bool get cameraOnly =>
      settings['camera_only'] == true || settings['allow_gallery'] == false || client['requirements']?['camera_only'] == true;
}

/// A locally stored answer. value is {"v": ...} or {"na": true}.
class Answer {
  final String questionId;
  Map<String, dynamic> value;
  String? remarks;
  DateTime answeredAt;
  Answer(this.questionId, this.value, this.remarks, this.answeredAt);
  dynamic get v => value['v'];
  bool get na => value['na'] == true;
}

class LocalMedia {
  final Map<String, dynamic> row;
  LocalMedia(this.row);
  String get clientUuid => row['client_uuid'];
  String get auditId => row['audit_id'];
  String? get questionId => row['question_id'];
  String get kind => row['kind'];
  String get path => row['path'];
  String get mime => row['mime'];
  String? get remarks => row['remarks'];
  bool get uploaded => row['uploaded'] == 1;
  bool get deleted => row['deleted'] == 1;
  String? get serverId => row['server_id'];
  String? get lastError => row['last_error'];
  double? get duration => (row['duration'] as num?)?.toDouble();
  DateTime? get capturedAt => row['captured_at'] == null ? null : DateTime.parse(row['captured_at']);
}
