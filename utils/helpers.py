from django.utils import timezone
from exams.models import ExamAttempt, Answer, Result
from decimal import Decimal
from datetime import timedelta


def auto_evaluate_mcq(attempt, question, student_answer):
    """Auto-evaluate MCQ questions"""
    if question.type == 'mcq':
        for option in question.options:
            if option.get('isCorrect') and option.get('text') == student_answer:
                return question.points
    elif question.type == 'multiple_mcq':
        correct_answers = set(question.correct_answers)
        student_answers = set(student_answer) if isinstance(student_answer, list) else {student_answer}
        if correct_answers == student_answers:
            return question.points
    return Decimal('0')


def calculate_exam_result(attempt):
    """Calculate exam result for student"""
    total_marks = attempt.exam.total_marks
    obtained_marks = Decimal('0')
    
    # Calculate scores for all answers
    answers = attempt.answers.all()
    for answer in answers:
        question = answer.question
        
        # Auto-evaluate MCQ
        if question.type in ['mcq', 'multiple_mcq']:
            score = auto_evaluate_mcq(attempt, question, answer.answer)
            answer.score = score
            answer.save()
        
        obtained_marks += answer.score if answer.score else Decimal('0')
    
    attempt.total_score = total_marks
    attempt.obtained_score = obtained_marks
    attempt.save()
    
    # Create or update result
    percentage = (obtained_marks / total_marks * 100) if total_marks > 0 else 0
    status = 'pass' if obtained_marks >= attempt.exam.passing_marks else 'fail'
    
    result, created = Result.objects.update_or_create(
        attempt=attempt,
        defaults={
            'exam': attempt.exam,
            'student': attempt.student,
            'total_marks': total_marks,
            'obtained_marks': obtained_marks,
            'percentage': percentage,
            'status': status,
            'submitted_at': attempt.submit_time,
        }
    )
    
    return result


def check_exam_eligibility(user, exam):
    """Check if student is eligible to attempt exam"""
    now = timezone.now()
    
    # Check if exam is published
    if not exam.is_published:
        return False, "Exam is not published yet"
    
    # Check if exam has started
    if now < exam.start_time:
        return False, "Exam has not started yet"
    
    # Check if exam has ended
    if now > exam.end_time:
        return False, "Exam has ended"
    
    # Check department restrictions
    if exam.allowed_departments and user.department not in exam.allowed_departments:
        return False, "You are not allowed to attempt this exam"
    
    # Check if already attempted
    if ExamAttempt.objects.filter(exam=exam, student=user).exists():
        return False, "You have already attempted this exam"
    
    return True, "Eligible to attempt"


def get_attempt_remaining_time(attempt):
    """Get remaining time for exam attempt"""
    end_time = attempt.start_time + timedelta(minutes=attempt.exam.duration)
    now = timezone.now()
    
    if now > end_time:
        return 0
    
    remaining = end_time - now
    return int(remaining.total_seconds())


def execute_code(code, language, test_cases):
    """Execute code against test cases (stub for now)"""
    # This would integrate with a code execution service
    # For now, returning placeholder response
    results = []
    for test_case in test_cases:
        results.append({
            'testCase': test_case,
            'passed': False,
            'actualOutput': '',
            'error': 'Code execution service not configured'
        })
    return results
