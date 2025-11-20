from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey
from sqlalchemy.orm import relationship, declarative_base
from datetime import datetime

Base = declarative_base()

class Question(Base):
    __tablename__='questions'
    id=Column(Integer, primary_key=True)
    image_path=Column(String)
    explanation_image=Column(String)
    correct_option=Column(String(1))

class Attempt(Base):
    __tablename__='attempts'
    id=Column(Integer, primary_key=True)
    user_id=Column(String)
    started_at=Column(DateTime, default=datetime.utcnow)
    finished_at=Column(DateTime)
    score=Column(Float)
    correct_marks=Column(Float, default=2.0)
    incorrect_marks=Column(Float, default=-0.67)
    not_answer_marks=Column(Float, default=0.0)

class Selection(Base):
    __tablename__='selections'
    id=Column(Integer, primary_key=True)
    attempt_id=Column(Integer, ForeignKey('attempts.id'))
    question_id=Column(Integer, ForeignKey('questions.id'))
    marked_option=Column(String(1))
    attempt = relationship('Attempt', backref='selections')
