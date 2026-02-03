from rest_framework import serializers
from accounts.models import User
from exams.models import Exam, Question, ExamAttempt, Answer, Result
from datetime import datetime
from django.utils import timezone


class QuestionSerializer(serializers.ModelSerializer):
    """Serializer for Question"""
    class Meta:
        model = Question
        fields = ['id', 'type', 'text', 'points', 'options', 'correct_answers', 
                  'coding_language', 'test_cases', 'sample_input', 'sample_output', 
                  'sample_answer', 'order']
    
    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Don't include correct answers in student view
        request = self.context.get('request')
        if request and request.user.role == 'student':
            data.pop('correct_answers', None)
        return data


class ExamListSerializer(serializers.ModelSerializer):
    """Serializer for Exam list view"""
    status = serializers.SerializerMethodField()
    has_attempted = serializers.SerializerMethodField()
    
    class Meta:
        model = Exam
        fields = ['id', 'title', 'description', 'start_time', 'end_time', 
                  'duration', 'total_marks', 'is_published', 'status', 'has_attempted']
    
    def get_status(self, obj):
        now = timezone.now()
        if now < obj.start_time:
            return 'upcoming'
        elif now > obj.end_time:
            return 'completed'
        else:
            return 'ongoing'
    
    def get_has_attempted(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            return ExamAttempt.objects.filter(exam=obj, student=request.user).exists()
        return False


class ExamDetailSerializer(serializers.ModelSerializer):
    """Serializer for Exam detail view"""
    questions = QuestionSerializer(many=True, read_only=True)
    status = serializers.SerializerMethodField()
    remaining_time = serializers.SerializerMethodField()
    
    class Meta:
        model = Exam
        fields = ['id', 'title', 'description', 'exam_type', 'start_time', 'end_time',
                  'duration', 'total_marks', 'passing_marks', 'is_published', 'instructions',
                  'status', 'remaining_time', 'questions']
    
    def get_status(self, obj):
        now = timezone.now()
        if now < obj.start_time:
            return 'upcoming'
        elif now > obj.end_time:
            return 'completed'
        else:
            return 'ongoing'
    
    def get_remaining_time(self, obj):
        now = timezone.now()
        if now < obj.start_time:
            return None
        elif now > obj.end_time:
            return 0
        else:
            delta = obj.end_time - now
            return int(delta.total_seconds())


class ExamCreateUpdateSerializer(serializers.ModelSerializer):
    """Serializer for creating/updating Exam"""
    class Meta:
        model = Exam
        fields = ['title', 'description', 'exam_type', 'start_time', 'end_time',
                  'duration', 'total_marks', 'passing_marks', 'instructions', 'allowed_departments']
    
    def validate(self, attrs):
        if attrs.get('start_time') >= attrs.get('end_time'):
            raise serializers.ValidationError('End time must be after start time')
        return attrs


class ExamAttemptSerializer(serializers.ModelSerializer):
    """Serializer for Exam Attempt"""
    questions = serializers.SerializerMethodField()
    
    class Meta:
        model = ExamAttempt
        fields = ['id', 'start_time', 'submit_time', 'status', 'total_score', 
                  'obtained_score', 'questions']
    
    def get_questions(self, obj):
        questions = obj.exam.questions.all()
        return QuestionSerializer(questions, many=True, context=self.context).data


class AnswerSerializer(serializers.ModelSerializer):
    """Serializer for Answer"""
    class Meta:
        model = Answer
        fields = ['id', 'question', 'answer', 'code', 'score', 'feedback']
    
    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Don't show feedback until result is published
        request = self.context.get('request')
        if request and request.user.role == 'student':
            data.pop('feedback', None)
        return data


class AnswerSaveSerializer(serializers.ModelSerializer):
    """Serializer for saving answers"""
    class Meta:
        model = Answer
        fields = ['question', 'answer', 'code']


class ResultDetailSerializer(serializers.ModelSerializer):
    """Serializer for Result details"""
    answers = serializers.SerializerMethodField()
    
    class Meta:
        model = Result
        fields = ['id', 'exam', 'total_marks', 'obtained_marks', 'percentage', 
                  'status', 'submitted_at', 'answers']
    
    def get_answers(self, obj):
        answers = obj.attempt.answers.all()
        result_data = []
        for answer in answers:
            question = answer.question
            data = {
                'question_id': str(question.id),
                'question_text': question.text,
                'question_type': question.type,
                'max_points': float(question.points),
                'student_answer': answer.answer,
                'score_obtained': float(answer.score) if answer.score else 0,
                'feedback': answer.feedback,
            }
            if question.type in ['mcq', 'multiple_mcq']:
                # Get correct answer from options
                if question.type == 'mcq':
                    for option in question.options:
                        if option.get('isCorrect'):
                            data['correct_answer'] = option.get('text')
                            break
                else:
                    data['correct_answer'] = question.correct_answers
            result_data.append(data)
        return result_data


class ResultListSerializer(serializers.ModelSerializer):
    """Serializer for Result list"""
    student_name = serializers.CharField(source='student.name', read_only=True)
    enrollment_id = serializers.CharField(source='student.enrollment_id', read_only=True)
    
    class Meta:
        model = Result
        fields = ['id', 'student_name', 'enrollment_id', 'total_marks', 
                  'obtained_marks', 'percentage', 'status', 'submitted_at']


class ExamStaffSerializer(serializers.ModelSerializer):
    """Serializer for staff exam management"""
    questions = QuestionSerializer(many=True, read_only=True)
    total_attempts = serializers.SerializerMethodField()
    submitted_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Exam
        fields = ['id', 'title', 'description', 'exam_type', 'start_time', 'end_time',
                  'duration', 'total_marks', 'passing_marks', 'is_published', 'instructions',
                  'allowed_departments', 'questions', 'total_attempts', 'submitted_count', 'created_at']
    
    def get_total_attempts(self, obj):
        return obj.attempts.count()
    
    def get_submitted_count(self, obj):
        return obj.attempts.filter(status__in=['submitted', 'auto_submitted']).count()


class SubmissionDetailSerializer(serializers.Serializer):
    """Serializer for submission details"""
    student_info = serializers.SerializerMethodField()
    exam_info = serializers.SerializerMethodField()
    answers = serializers.SerializerMethodField()
    
    def get_student_info(self, obj):
        student = obj.student
        return {
            'id': str(student.id),
            'name': student.name,
            'enrollment_id': student.enrollment_id,
            'department': student.department,
        }
    
    def get_exam_info(self, obj):
        return {
            'title': obj.exam.title,
            'total_marks': float(obj.exam.total_marks),
            'duration': obj.exam.duration,
        }
    
    def get_answers(self, obj):
        answers = obj.answers.all()
        result_data = []
        for answer in answers:
            question = answer.question
            needs_evaluation = question.type in ['descriptive', 'coding']
            
            data = {
                'question_id': str(question.id),
                'question_text': question.text,
                'question_type': question.type,
                'max_points': float(question.points),
                'student_answer': answer.answer if not needs_evaluation else answer.code,
                'score': float(answer.score) if answer.score else None,
                'needs_manual_evaluation': needs_evaluation and answer.score is None,
                'feedback': answer.feedback,
            }
            
            if question.type == 'mcq':
                for option in question.options:
                    if option.get('isCorrect'):
                        data['correct_answer'] = option.get('text')
                        break
            
            result_data.append(data)
        return result_data
