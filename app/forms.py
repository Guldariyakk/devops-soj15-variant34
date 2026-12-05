"""Веб-формалар (Flask-WTF): CSRF токені барлық өзгертетін формаларға автоматты қосылады."""
from flask_wtf import FlaskForm
from flask_wtf.file import FileField
from wtforms import DecimalField, StringField
from wtforms.validators import DataRequired, Length, NumberRange


class UploadForm(FlaskForm):
    student_name = StringField("Студенттің аты-жөні")
    group_name = StringField("Оқу тобы")
    topic = StringField("Курстық жұмыстың тақырыбы")
    discipline = StringField("Пән")
    file = FileField("Курстық жұмыс файлы")


class ManualResultForm(FlaskForm):
    originality = DecimalField(
        "Түпнұсқалық (%)",
        places=2,
        validators=[
            DataRequired("Пайызды енгізіңіз"),
            NumberRange(min=0, max=100, message="0 мен 100 аралығындағы сан енгізіңіз"),
        ],
    )
    source = StringField(
        "Нәтиже көзі",
        validators=[
            DataRequired("Нәтиже көзін көрсетіңіз"),
            Length(min=2, max=150, message="2–150 таңба"),
        ],
    )


class ActionForm(FlaskForm):
    """Жою / қайта тексеру сияқты әрекеттер үшін тек CSRF токені бар форма."""
