from rest_framework import serializers
from .models import Quiz, Question, Answer,Result

# Learner-facing: never include which option is correct. Scoring happens on the server
# (QuizResultAPIView); admins edit answers through the quiz manage API instead.
class AnswerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Answer
        exclude = ["correct"]

class QuestionSerializer(serializers.ModelSerializer):
    answers = AnswerSerializer(many=True, read_only=True, source='get_answers')
    allow_custom_answer = serializers.BooleanField(source='custom_answer_enabled', read_only=True)

    class Meta:
        model = Question
        exclude = ["expected_answer"]  # learner-facing: hide the accepted written answer

class QuizSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True) 
    questions = QuestionSerializer(many=True, read_only=True, source='get_questions')

    class Meta:
        model = Quiz
        fields = ["id", "quiz_name", "topic", "department", "quiz_type", "no_of_questions", "time", "passing_score_percentage", "questions"]

        
class ResultSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source='user.trainee.name', read_only=True)
    employee_department=serializers.CharField(source='user.trainee.department', read_only=True)
    employee_username = serializers.CharField(source='user.username', read_only=True)
    score = serializers.SerializerMethodField()
    
    class Meta:
        model=Result
        fields = ['id', 'employee_name','employee_department','employee_username', 'score', 'quiz', 'date_attempted']

    def get_score(self, obj):
        return round(obj.score, 2)
