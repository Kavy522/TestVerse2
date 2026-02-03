from django.urls import path, include
from rest_framework.routers import DefaultRouter
from exams.views import (
    StudentExamListView, StudentExamDetailView, StudentStartExamView,
    StudentSaveAnswerView, StudentSubmitExamView, StudentExamResultView,
    StaffExamViewSet, StaffQuestionViewSet, StaffSubmissionDetailView,
    StaffEvaluateAnswerView, StaffResultListView
)

router = DefaultRouter()
router.register(r'staff/exams', StaffExamViewSet, basename='staff-exams')

urlpatterns = [
    path('', include(router.urls)),
    
    # Student endpoints
    path('exams/available/', StudentExamListView.as_view(), name='available-exams'),
    path('exams/<uuid:id>/', StudentExamDetailView.as_view(), name='exam-detail'),
    path('exams/<uuid:exam_id>/attempt/', StudentStartExamView.as_view(), name='start-exam'),
    path('exams/<uuid:exam_id>/attempt/save/', StudentSaveAnswerView.as_view(), name='save-answer'),
    path('exams/<uuid:exam_id>/attempt/submit/', StudentSubmitExamView.as_view(), name='submit-exam'),
    path('exams/<uuid:exam_id>/result/', StudentExamResultView.as_view(), name='exam-result'),
    
    # Staff endpoints - Questions
    path('staff/exams/<uuid:exam_id>/questions/', StaffQuestionViewSet.as_view({
        'get': 'list',
        'post': 'create'
    }), name='exam-questions'),
    path('staff/questions/<uuid:id>/', StaffQuestionViewSet.as_view({
        'get': 'retrieve',
        'put': 'update',
        'patch': 'partial_update',
        'delete': 'destroy'
    }), name='question-detail'),
    
    # Staff endpoints - Submissions
    path('staff/submissions/<uuid:attempt_id>/', StaffSubmissionDetailView.as_view(), name='submission-detail'),
    path('staff/submissions/<uuid:attempt_id>/evaluate/', StaffEvaluateAnswerView.as_view(), name='evaluate-answer'),
    
    # Staff endpoints - Results
    path('staff/exams/<uuid:exam_id>/results/', StaffResultListView.as_view(), name='exam-results'),
]
