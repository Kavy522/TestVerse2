from rest_framework import viewsets, status, generics, permissions, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db.models import Q
from exams.models import Exam, Question, ExamAttempt, Answer, Result
from exams.serializers import (
    ExamListSerializer, ExamDetailSerializer, ExamCreateUpdateSerializer,
    QuestionSerializer, ExamAttemptSerializer, AnswerSaveSerializer,
    ResultDetailSerializer, ResultListSerializer, ExamStaffSerializer,
    SubmissionDetailSerializer
)
from utils.permissions import IsStudent, IsStaff, IsExamCreator, IsExamNotStarted, CanAttemptExam
from utils.helpers import (
    check_exam_eligibility, get_attempt_remaining_time,
    calculate_exam_result, auto_evaluate_mcq
)
from datetime import timedelta
from decimal import Decimal


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


# ============ STUDENT VIEWS ============

class StudentExamListView(generics.ListAPIView):
    """List available exams for students"""
    serializer_class = ExamListSerializer
    permission_classes = [permissions.IsAuthenticated, IsStudent]
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description']
    ordering_fields = ['start_time', 'end_time', 'created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        now = timezone.now()
        user = self.request.user
        
        # Get exams that are published
        exams = Exam.objects.filter(is_published=True)
        
        # Filter by department if allowed_departments is set
        exams = exams.filter(
            Q(allowed_departments=[]) | Q(allowed_departments__contains=user.department)
        )
        
        # Filter by status if provided
        status_filter = self.request.query_params.get('status')
        if status_filter == 'upcoming':
            exams = exams.filter(start_time__gt=now)
        elif status_filter == 'ongoing':
            exams = exams.filter(start_time__lte=now, end_time__gte=now)
        elif status_filter == 'completed':
            exams = exams.filter(end_time__lt=now)
        
        return exams.distinct()


class StudentExamDetailView(generics.RetrieveAPIView):
    """Get exam details for student"""
    serializer_class = ExamDetailSerializer
    permission_classes = [permissions.IsAuthenticated, IsStudent]
    lookup_field = 'id'
    
    def get_queryset(self):
        now = timezone.now()
        user = self.request.user
        
        # Only published exams within allowed time
        return Exam.objects.filter(
            is_published=True,
            start_time__lte=now,
            end_time__gte=now
        )


class StudentStartExamView(generics.CreateAPIView):
    """Start exam attempt for student"""
    permission_classes = [permissions.IsAuthenticated, IsStudent]
    
    def create(self, request, *args, **kwargs):
        exam_id = kwargs.get('exam_id')
        try:
            exam = Exam.objects.get(id=exam_id)
        except Exam.DoesNotExist:
            return Response({'error': 'Exam not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Check eligibility
        eligible, message = check_exam_eligibility(request.user, exam)
        if not eligible:
            return Response({'error': message}, status=status.HTTP_400_BAD_REQUEST)
        
        # Create attempt
        start_time = timezone.now()
        end_time = start_time + timedelta(minutes=exam.duration)
        
        attempt = ExamAttempt.objects.create(
            exam=exam,
            student=request.user,
            start_time=start_time,
        )
        
        # Create answer records for all questions
        for question in exam.questions.all():
            Answer.objects.create(
                attempt=attempt,
                question=question,
                answer={}
            )
        
        serializer = ExamAttemptSerializer(attempt, context={'request': request})
        return Response({
            'message': 'Exam attempt started',
            'attemptId': str(attempt.id),
            'startTime': attempt.start_time,
            'endTime': end_time,
            'questions': serializer.data['questions']
        }, status=status.HTTP_201_CREATED)


class StudentSaveAnswerView(generics.UpdateAPIView):
    """Save answer during exam"""
    permission_classes = [permissions.IsAuthenticated, IsStudent]
    serializer_class = AnswerSaveSerializer
    lookup_field = 'id'
    
    def get_queryset(self):
        return ExamAttempt.objects.filter(student=self.request.user)
    
    def update(self, request, *args, **kwargs):
        attempt_id = kwargs.get('attempt_id')
        try:
            attempt = ExamAttempt.objects.get(id=attempt_id, student=request.user)
        except ExamAttempt.DoesNotExist:
            return Response({'error': 'Attempt not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Check if exam is still ongoing
        end_time = attempt.start_time + timedelta(minutes=attempt.exam.duration)
        if timezone.now() > end_time:
            return Response({'error': 'Exam time has expired'}, status=status.HTTP_400_BAD_REQUEST)
        
        question_id = request.data.get('questionId')
        answer_data = request.data.get('answer')
        code = request.data.get('code')
        
        try:
            answer = Answer.objects.get(attempt=attempt, question_id=question_id)
        except Answer.DoesNotExist:
            return Response({'error': 'Answer not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Save answer
        answer.answer = answer_data
        if code:
            answer.code = code
        answer.save()
        
        return Response({
            'success': True,
            'savedAt': timezone.now()
        }, status=status.HTTP_200_OK)


class StudentSubmitExamView(generics.CreateAPIView):
    """Submit exam"""
    permission_classes = [permissions.IsAuthenticated, IsStudent]
    
    def create(self, request, *args, **kwargs):
        attempt_id = kwargs.get('attempt_id')
        try:
            attempt = ExamAttempt.objects.get(id=attempt_id, student=request.user)
        except ExamAttempt.DoesNotExist:
            return Response({'error': 'Attempt not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Check if already submitted
        if attempt.status != 'in_progress':
            return Response({'error': 'Exam already submitted'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Mark as submitted
        attempt.submit_time = timezone.now()
        attempt.status = 'submitted'
        attempt.save()
        
        # Calculate result
        result = calculate_exam_result(attempt)
        
        return Response({
            'success': True,
            'message': 'Exam submitted successfully',
            'submittedAt': attempt.submit_time,
            'totalScore': float(attempt.total_score),
            'obtainedScore': float(attempt.obtained_score)
        }, status=status.HTTP_200_OK)


class StudentExamResultView(generics.RetrieveAPIView):
    """Get student's exam result"""
    permission_classes = [permissions.IsAuthenticated, IsStudent]
    serializer_class = ResultDetailSerializer
    lookup_field = 'exam_id'
    
    def get_queryset(self):
        return Result.objects.filter(student=self.request.user)
    
    def get_object(self):
        exam_id = self.kwargs.get('exam_id')
        try:
            result = Result.objects.get(exam_id=exam_id, student=self.request.user)
            return result
        except Result.DoesNotExist:
            return Response({'error': 'Result not found'}, status=status.HTTP_404_NOT_FOUND)


# ============ STAFF VIEWS ============

class StaffExamViewSet(viewsets.ModelViewSet):
    """Staff exam management"""
    permission_classes = [permissions.IsAuthenticated, IsStaff]
    pagination_class = StandardResultsSetPagination
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['title', 'description']
    ordering_fields = ['start_time', 'end_time', 'created_at']
    ordering = ['-created_at']
    
    def get_serializer_class(self):
        if self.action in ['create', 'update', 'partial_update']:
            return ExamCreateUpdateSerializer
        return ExamStaffSerializer
    
    def get_queryset(self):
        user = self.request.user
        if user.role == 'admin':
            return Exam.objects.all()
        return Exam.objects.filter(created_by=user)
    
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exam = serializer.save(created_by=request.user)
        return Response(
            ExamStaffSerializer(exam).data,
            status=status.HTTP_201_CREATED
        )
    
    def update(self, request, *args, **kwargs):
        exam = self.get_object()
        # Check if exam has not started
        if exam.start_time <= timezone.now():
            return Response(
                {'error': 'Cannot modify exam after it has started'},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().update(request, *args, **kwargs)
    
    def destroy(self, request, *args, **kwargs):
        exam = self.get_object()
        # Check if exam has not started
        if exam.start_time <= timezone.now():
            return Response(
                {'error': 'Cannot delete exam after it has started'},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().destroy(request, *args, **kwargs)
    
    @action(detail=True, methods=['post'], url_path='publish')
    def publish_exam(self, request, pk=None):
        exam = self.get_object()
        exam.is_published = True
        exam.save()
        return Response({'message': 'Exam published successfully'})
    
    @action(detail=True, methods=['post'], url_path='unpublish')
    def unpublish_exam(self, request, pk=None):
        exam = self.get_object()
        exam.is_published = False
        exam.save()
        return Response({'message': 'Exam unpublished successfully'})
    
    @action(detail=True, methods=['get'], url_path='submissions')
    def get_submissions(self, request, pk=None):
        exam = self.get_object()
        attempts = exam.attempts.filter(status__in=['submitted', 'auto_submitted'])
        page = self.paginate_queryset(attempts)
        
        if page is not None:
            data = [{
                'attemptId': str(attempt.id),
                'studentName': attempt.student.name,
                'enrollmentId': attempt.student.enrollment_id,
                'startTime': attempt.start_time,
                'submitTime': attempt.submit_time,
                'totalScore': float(attempt.total_score) if attempt.total_score else 0,
                'obtainedScore': float(attempt.obtained_score) if attempt.obtained_score else 0,
                'status': attempt.status,
            } for attempt in page]
            return self.get_paginated_response(data)
        
        return Response([])
    
    @action(detail=True, methods=['post'], url_path='finalize-results')
    def finalize_results(self, request, pk=None):
        exam = self.get_object()
        results = exam.results.all()
        
        total = results.count()
        passed = results.filter(status='pass').count()
        failed = total - passed
        
        avg_score = Decimal('0')
        if results.exists():
            avg_score = results.aggregate(
                avg=models.Avg('obtained_marks')
            )['avg'] or 0
        
        return Response({
            'success': True,
            'totalStudents': total,
            'passed': passed,
            'failed': failed,
            'averageScore': float(avg_score)
        })
    
    @action(detail=True, methods=['get'], url_path='statistics')
    def exam_statistics(self, request, pk=None):
        exam = self.get_object()
        results = exam.results.all()
        
        if not results.exists():
            return Response({'error': 'No results yet'}, status=status.HTTP_404_NOT_FOUND)
        
        total_attempts = exam.attempts.count()
        avg_score = float(results.aggregate(
            avg=models.Avg('obtained_marks')
        )['avg'] or 0)
        highest = float(results.aggregate(
            max=models.Max('obtained_marks')
        )['max'] or 0)
        lowest = float(results.aggregate(
            min=models.Min('obtained_marks')
        )['min'] or 0)
        pass_percentage = (results.filter(status='pass').count() / total_attempts * 100) if total_attempts > 0 else 0
        
        return Response({
            'totalAttempts': total_attempts,
            'averageScore': avg_score,
            'highestScore': highest,
            'lowestScore': lowest,
            'passPercentage': pass_percentage,
        })


class StaffQuestionViewSet(viewsets.ModelViewSet):
    """Staff question management"""
    permission_classes = [permissions.IsAuthenticated, IsStaff]
    serializer_class = QuestionSerializer
    lookup_field = 'id'
    
    def get_queryset(self):
        exam_id = self.kwargs.get('exam_id')
        return Question.objects.filter(exam_id=exam_id)
    
    def create(self, request, *args, **kwargs):
        exam_id = kwargs.get('exam_id')
        exam = Exam.objects.get(id=exam_id)
        
        # Check permissions
        if exam.created_by != request.user and request.user.role != 'admin':
            return Response({'error': 'Permission denied'}, status=status.HTTP_403_FORBIDDEN)
        
        # Check if exam has started
        if exam.start_time <= timezone.now():
            return Response(
                {'error': 'Cannot add questions after exam has started'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(exam=exam)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    
    def update(self, request, *args, **kwargs):
        question = self.get_object()
        
        # Check if exam has started
        if question.exam.start_time <= timezone.now():
            return Response(
                {'error': 'Cannot modify question after exam has started'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        return super().update(request, *args, **kwargs)
    
    def destroy(self, request, *args, **kwargs):
        question = self.get_object()
        
        # Check if exam has started
        if question.exam.start_time <= timezone.now():
            return Response(
                {'error': 'Cannot delete question after exam has started'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        return super().destroy(request, *args, **kwargs)


class StaffSubmissionDetailView(generics.RetrieveAPIView):
    """Get submission details for evaluation"""
    permission_classes = [permissions.IsAuthenticated, IsStaff]
    lookup_field = 'attempt_id'
    
    def get_queryset(self):
        return ExamAttempt.objects.all()
    
    def retrieve(self, request, *args, **kwargs):
        attempt_id = kwargs.get('attempt_id')
        try:
            attempt = ExamAttempt.objects.get(id=attempt_id)
        except ExamAttempt.DoesNotExist:
            return Response({'error': 'Attempt not found'}, status=status.HTTP_404_NOT_FOUND)
        
        serializer = SubmissionDetailSerializer(attempt)
        return Response(serializer.data)


class StaffEvaluateAnswerView(generics.CreateAPIView):
    """Evaluate descriptive/coding answers"""
    permission_classes = [permissions.IsAuthenticated, IsStaff]
    
    def create(self, request, *args, **kwargs):
        attempt_id = kwargs.get('attempt_id')
        question_id = request.data.get('questionId')
        score = request.data.get('score')
        feedback = request.data.get('feedback', '')
        
        try:
            answer = Answer.objects.get(
                attempt_id=attempt_id,
                question_id=question_id
            )
        except Answer.DoesNotExist:
            return Response({'error': 'Answer not found'}, status=status.HTTP_404_NOT_FOUND)
        
        # Update answer with score and feedback
        answer.score = Decimal(str(score))
        answer.feedback = feedback
        answer.evaluated_by = request.user
        answer.save()
        
        return Response({
            'success': True,
            'message': 'Answer evaluated successfully'
        }, status=status.HTTP_200_OK)


class StaffResultListView(generics.ListAPIView):
    """List all results for an exam"""
    permission_classes = [permissions.IsAuthenticated, IsStaff]
    serializer_class = ResultListSerializer
    pagination_class = StandardResultsSetPagination
    lookup_field = 'exam_id'
    
    def get_queryset(self):
        exam_id = self.kwargs.get('exam_id')
        return Result.objects.filter(exam_id=exam_id)


from django.db import models
