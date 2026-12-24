from django.db import models
from django.core.exceptions import ValidationError
import re

from user.models import *


def normalize_answer(text):
    """Lowercase and collapse whitespace so typed answers compare loosely."""
    return re.sub(r"\s+", " ", (text or "")).strip().lower()

Department=[
    ('HR', 'Human Resources'),
    ('IT', 'Information Technology'),
    ('Finance', 'Finance'),
    ('Marketing', 'Marketing'),
    ('Sales', 'Sales'),
    ('Operations', 'Operations'),
    ('Support', 'Support'),
    ('Training', 'Training'),
    ('Development', 'Development'),
    ('Design', 'Design'),
    ('AISC Steel Detailing', 'AISC Steel Detailing'),
    ('Tekla', 'Tekla'),
    ('Shop Editing', 'Shop Editing'),
    ('Shop Editor Training', 'Shop Editor Training'),
]

class Quiz(models.Model):
    QUIZ_TYPE_CHOICES = [
        ('homework', 'Homework'),
        ('pre-assessment', 'Pre Assessment'),
        ('post-assessment', 'Post Assessment'),
        ('daily-quiz', 'Daily Quiz'),
        ('weekly-quiz', 'Weekly Quiz'),
        ('monthly-quiz', 'Monthly Quiz'),
        ('final-exam', 'Final Exam'),
    ]
    quiz_name=models.CharField(max_length=150)
    topic=models.CharField(max_length=150)
    department=models.CharField(
        max_length=50,
        choices=Department,
        default='IT',
        help_text="primary department (first of departments)")
    departments = models.JSONField(default=list, blank=True, help_text="all departments whose learners see the quiz")
    no_of_questions=models.IntegerField()
    time=models.IntegerField(help_text="duration of the quiz in minutes")
    passing_score_percentage=models.IntegerField(help_text="required score to pass in %")
    date=models.DateTimeField(null=True)
    start_date = models.DateTimeField(blank=True,null=True)
    end_date = models.DateTimeField(blank=True,null=True)  
    created_by = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='created_quizzes',blank=True,null=True)
    quiz_type = models.CharField(
        max_length=20,
        choices=QUIZ_TYPE_CHOICES,
        default='homework',
        help_text='Type of quiz (Homework, Pre Assessment, Post Assessment, etc.)'
    )

    def __str__(self):
        return f"{self.quiz_name}-{self.topic}"
    
    def get_questions(self):
        if _is_prefetched(self, 'question_set'):  # already ordered by with_questions()
            return self.question_set.all()
        # Explicit order: PostgreSQL returns rows in no guaranteed order otherwise
        return self.question_set.order_by('question_number', 'id')
    
    def save(self, *args, **kwargs):
        if not self.departments:
            self.departments = [self.department]
        self.department = self.departments[0]
        super().save(*args, **kwargs)

    class Meta:
        verbose_name_plural='Quizzes'

def _is_prefetched(obj, name):
    return name in getattr(obj, '_prefetched_objects_cache', {})


def with_questions(quizzes):
    """Load questions and their options for many quizzes in 3 queries instead of a few per question."""
    return quizzes.prefetch_related(models.Prefetch(
        'question_set',
        queryset=Question.objects.order_by('question_number', 'id').prefetch_related(
            models.Prefetch('answer_set', queryset=Answer.objects.order_by('id'))
        ),
    ))


def in_department(department, prefix=""):
    """Q filter for quizzes visible to a department (departments is a JSON list)."""
    return models.Q(**{f"{prefix}departments__icontains": f'"{department}"'})


class Question(models.Model):
    question_number=models.IntegerField()
    question=models.CharField(max_length=500, blank=True, default='', help_text="optional if a question image is uploaded")
    question_image=models.ImageField(upload_to='quiz/questions/', blank=True, null=True, help_text="diagram/image for the question; can be the complete question")
    quiz=models.ForeignKey(Quiz, on_delete=models.CASCADE)
    allow_custom_answer=models.BooleanField(default=True, help_text="show a 'write your own answer' box (always shown when the question has no options)")
    expected_answer=models.CharField(max_length=500, blank=True, default='', help_text="optional: a written answer matching this (or the correct option's text) is marked correct automatically; other written answers can be reviewed under Result answers")

    def __str__(self):
        return self.question or f"Question {self.question_number} (image)"

    def clean(self):
        if not self.question and not self.question_image:
            raise ValidationError("Enter the question text or upload a question image.")
    
    def get_answers(self):
        if _is_prefetched(self, 'answer_set'):  # already ordered by with_questions()
            return self.answer_set.all()
        return self.answer_set.order_by('id')

    @property
    def custom_answer_enabled(self):
        """Questions without options are always written-answer questions."""
        if _is_prefetched(self, 'answer_set'):
            return self.allow_custom_answer or not self.answer_set.all()
        return self.allow_custom_answer or not self.answer_set.exists()

    def matches_typed_answer(self, text):
        typed = normalize_answer(text)
        if not typed:
            return False
        accepted = [self.expected_answer] + list(
            self.answer_set.filter(correct=True).values_list('answer', flat=True)
        )
        return any(typed == normalize_answer(a) for a in accepted if a)

class Answer(models.Model):
    answer=models.CharField(max_length=500, blank=True, default='', help_text="optional if an option image is uploaded")
    answer_image=models.ImageField(upload_to='quiz/answers/', blank=True, null=True, help_text="image for this option; can be the complete option")
    correct=models.BooleanField(default=False)
    question=models.ForeignKey(Question, on_delete=models.CASCADE)

    def __str__(self):
        return f"Answer-{self.answer or '(image)'},Correct-{self.correct}"

    def clean(self):
        if not self.answer and not self.answer_image:
            raise ValidationError("Enter the option text or upload an option image.")

    def image_url(self, request):
        return request.build_absolute_uri(self.answer_image.url) if self.answer_image else None
    
class Result(models.Model):
    quiz=models.ForeignKey(Quiz, on_delete=models.CASCADE)
    user=models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    score=models.FloatField()
    date_attempted = models.DateTimeField(auto_now_add=True, null=True,blank=True)
    certificate = models.FileField(upload_to='certificates/', blank=True, null=True)
    correct_questions = models.IntegerField(default=0)
    wrong_questions = models.IntegerField(default=0)
    unattempted_questions = models.IntegerField(default=0)
 

    def __str__(self):
        return str(self.user)

    def recalculate(self):
        """Recompute counts and score from the saved answers (e.g. after manual review)."""
        answers = self.resultanswer_set.all()
        attempted = answers.exclude(selected_answer__isnull=True, custom_answer='')
        self.correct_questions = answers.filter(is_correct=True).count()
        self.wrong_questions = attempted.filter(is_correct=False).count()
        total = self.quiz.no_of_questions or 1
        self.score = round(self.correct_questions * 100 / total, 2)
        self.save()
    
class ResultAnswer(models.Model):
    result = models.ForeignKey(Result, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_answer = models.ForeignKey(Answer, on_delete=models.SET_NULL, null=True, blank=True)
    custom_answer = models.TextField(blank=True, default='', help_text="answer typed by the user instead of picking an option")
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.result.user.username} - Q{self.question.id} - Correct: {self.is_correct}"