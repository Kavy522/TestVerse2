"""
API Tests for University Exam System
"""
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from exams.models import Exam, Question, ExamAttempt
from django.utils import timezone
from datetime import timedelta

User = get_user_model()


class UserRegistrationTestCase(APITestCase):
    """Test user registration"""
    
    def setUp(self):
        self.client = APIClient()
        self.register_url = '/api/v1/auth/register/'
    
    def test_register_student(self):
        """Test student registration"""
        data = {
            'email': 'student@example.com',
            'username': 'student',
            'name': 'John Student',
            'password': 'testpass123',
            'password_confirm': 'testpass123',
            'role': 'student',
            'department': 'Computer Science'
        }
        response = self.client.post(self.register_url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('token', response.data)
    
    def test_register_staff(self):
        """Test staff registration"""
        data = {
            'email': 'staff@example.com',
            'username': 'staff',
            'name': 'Jane Staff',
            'password': 'testpass123',
            'password_confirm': 'testpass123',
            'role': 'staff',
            'department': 'Computer Science'
        }
        response = self.client.post(self.register_url, data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class ExamTestCase(APITestCase):
    """Test exam functionality"""
    
    def setUp(self):
        self.client = APIClient()
        
        # Create users
        self.student = User.objects.create_user(
            email='student@example.com',
            username='student',
            password='testpass123',
            role='student',
            name='John Student',
            department='CS'
        )
        
        self.staff = User.objects.create_user(
            email='staff@example.com',
            username='staff',
            password='testpass123',
            role='staff',
            name='Jane Staff'
        )
        
        # Create exam
        now = timezone.now()
        self.exam = Exam.objects.create(
            title='Python Basics',
            description='Basic Python Programming',
            exam_type='mixed',
            start_time=now + timedelta(minutes=10),
            end_time=now + timedelta(minutes=70),
            duration=60,
            total_marks=100,
            passing_marks=40,
            is_published=True,
            created_by=self.staff
        )
        
        # Create questions
        self.question = Question.objects.create(
            exam=self.exam,
            type='mcq',
            text='What is Python?',
            points=10,
            options=[
                {'id': 1, 'text': 'Programming Language', 'isCorrect': True},
                {'id': 2, 'text': 'Snake', 'isCorrect': False}
            ],
            order=1
        )
    
    def test_get_available_exams(self):
        """Test getting available exams for student"""
        self.client.force_authenticate(user=self.student)
        response = self.client.get('/api/v1/exams/available/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
    
    def test_create_exam_by_staff(self):
        """Test creating exam by staff"""
        self.client.force_authenticate(user=self.staff)
        now = timezone.now()
        data = {
            'title': 'Java Advanced',
            'description': 'Advanced Java Programming',
            'exam_type': 'mixed',
            'start_time': now + timedelta(days=1),
            'end_time': now + timedelta(days=1, hours=2),
            'duration': 120,
            'total_marks': 200,
            'passing_marks': 80,
            'instructions': 'Answer all questions'
        }
        response = self.client.post('/api/v1/staff/exams/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class ExamAttemptTestCase(APITestCase):
    """Test exam attempt functionality"""
    
    def setUp(self):
        self.client = APIClient()
        
        # Create student
        self.student = User.objects.create_user(
            email='student@example.com',
            username='student',
            password='testpass123',
            role='student',
            name='John Student',
            department='CS'
        )
        
        # Create staff
        self.staff = User.objects.create_user(
            email='staff@example.com',
            username='staff',
            password='testpass123',
            role='staff',
            name='Jane Staff'
        )
        
        # Create exam
        now = timezone.now()
        self.exam = Exam.objects.create(
            title='Python Basics',
            description='Basic Python',
            exam_type='mixed',
            start_time=now - timedelta(minutes=5),
            end_time=now + timedelta(minutes=55),
            duration=60,
            total_marks=100,
            passing_marks=40,
            is_published=True,
            created_by=self.staff
        )
        
        # Create question
        self.question = Question.objects.create(
            exam=self.exam,
            type='mcq',
            text='What is Python?',
            points=100,
            options=[
                {'id': 1, 'text': 'Programming Language', 'isCorrect': True},
                {'id': 2, 'text': 'Snake', 'isCorrect': False}
            ],
            order=1
        )
    
    def test_start_exam(self):
        """Test starting exam attempt"""
        self.client.force_authenticate(user=self.student)
        response = self.client.post(f'/api/v1/exams/{self.exam.id}/attempt/')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('attemptId', response.data)
    
    def test_cannot_attempt_twice(self):
        """Test that student cannot attempt same exam twice"""
        self.client.force_authenticate(user=self.student)
        
        # First attempt
        response1 = self.client.post(f'/api/v1/exams/{self.exam.id}/attempt/')
        self.assertEqual(response1.status_code, status.HTTP_201_CREATED)
        
        # Second attempt should fail
        response2 = self.client.post(f'/api/v1/exams/{self.exam.id}/attempt/')
        self.assertEqual(response2.status_code, status.HTTP_400_BAD_REQUEST)
