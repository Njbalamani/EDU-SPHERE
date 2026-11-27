"""AI learning engine: mastery analysis, TF-IDF recommendations and tutoring helpers."""

import json
import re
import urllib.error
import urllib.request
from collections import defaultdict

from django.conf import settings
from django.db.models import Avg
from django.utils.html import strip_tags

from apps.assignments.models import Submission
from apps.courses.models import Course, Lesson, LessonProgress
from apps.exams.models import ExamResult
from .models import AIInteraction, LearningRecommendation

CONCEPT_LIBRARY = {
    "python": {
        "definition": "Python is a high-level, interpreted language whose readable syntax makes it ideal for automation, data analysis and AI.",
        "points": ["Variables store values; functions package reusable behaviour.", "Lists, dictionaries and sets are the core data structures.", "Indentation defines blocks instead of braces."],
        "example": "def greet(name): return f'Hello, {name}'",
        "tip": "Practice by writing one small function each day and testing it with different inputs.",
    },
    "algebra": {
        "definition": "Algebra uses symbols and rules to describe relationships and solve for unknown values.",
        "points": ["Keep equations balanced: whatever you do to one side, do to the other.", "Factorising reveals the structure of expressions.", "A solution makes the original equation true."],
        "example": "2x + 6 = 14 -> 2x = 8 -> x = 4",
        "tip": "Always substitute your answer back into the original equation to verify it.",
    },
    "calculus": {
        "definition": "Calculus studies continuous change through derivatives (rates) and integrals (accumulation).",
        "points": ["A derivative gives the slope of a curve at a point.", "An integral measures area under a curve.", "The fundamental theorem links the two ideas."],
        "example": "If f(x)=x^2, then f'(x)=2x.",
        "tip": "Sketch the function before differentiating; a picture makes the result easier to check.",
    },
    "physics": {
        "definition": "Physics models matter, energy and motion using measurable laws.",
        "points": ["Start with a diagram and list known quantities.", "Check units in every calculation.", "State which law applies before computing."],
        "example": "v = u + at describes velocity under constant acceleration.",
        "tip": "Practise unit conversions; most errors come from inconsistent units.",
    },
    "biology": {
        "definition": "Biology is the study of living systems, from cells to ecosystems.",
        "points": ["Structure and function are linked at every scale.", "Cells are the basic unit of life.", "Homeostasis keeps internal conditions stable."],
        "example": "Mitochondria produce ATP through cellular respiration.",
        "tip": "Draw concept maps linking processes to the organs or cells where they happen.",
    },
    "statistics": {
        "definition": "Statistics turns data into decisions by summarising, modelling and testing it.",
        "points": ["The mean is sensitive to outliers; the median is not.", "Correlation does not prove causation.", "A confidence interval communicates uncertainty."],
        "example": "For [2, 3, 3, 8], mean = 4 and median = 3.",
        "tip": "Plot the data first, then choose the appropriate summary measure.",
    },
    "history": {
        "definition": "History interprets evidence from the past to explain change and continuity.",
        "points": ["Distinguish primary from secondary sources.", "Consider cause, consequence and context.", "Compare perspectives before judging an event."],
        "example": "A treaty can be analysed by its political, economic and social causes.",
        "tip": "Build a timeline before writing an argument; chronology prevents confused reasoning.",
    },
}


def _topic_mastery(student):
    mastery = defaultdict(list)
    for result in ExamResult.objects.filter(student=student).only("details"):
        for detail in result.details or []:
            topic = detail.get("topic") or "General"
            points = detail.get("points") or 0
            if points:
                mastery[topic].append(float(detail.get("earned", 0)) / float(points))
    return {topic: round(sum(values) / len(values) * 100, 1) for topic, values in mastery.items()}


def student_context(student):
    enrollments = list(
        student.enrollments.select_related("course").filter(status="active").values_list("course_id", flat=True)
    )
    completed = LessonProgress.objects.filter(
        enrollment__student=student, completed=True
    ).select_related("lesson", "lesson__module", "lesson__module__course")
    completed_titles = [item.lesson.title for item in completed]
    mastery = _topic_mastery(student)
    weak_topics = sorted([(topic, score) for topic, score in mastery.items() if score < 70], key=lambda item: item[1])
    if not weak_topics:
        weak_topics = sorted(mastery.items(), key=lambda item: item[1])[:2]
    assignment_gaps = list(
        Submission.objects.filter(student=student, status="graded")
        .select_related("assignment")
        .values("assignment__title", "grade", "assignment__max_points")
    )
    for gap in assignment_gaps:
        maximum = float(gap["assignment__max_points"] or 100)
        if maximum and float(gap["grade"] or 0) / maximum < 0.7:
            weak_topics.append((gap["assignment__title"], round(float(gap["grade"]) / maximum * 100, 1)))
    profile = getattr(student, "student_profile", None)
    interests = list(getattr(profile, "interests", None) or [])
    goal = getattr(profile, "learning_goal", "") or ""
    return {
        "enrolled_course_ids": enrollments,
        "completed_lesson_titles": completed_titles,
        "mastery": mastery,
        "weak_topics": weak_topics[:6],
        "assignment_gaps": assignment_gaps,
        "interests": interests,
        "goal": goal,
        "exams_taken": ExamResult.objects.filter(student=student).count(),
        "average_exam_percentage": ExamResult.objects.filter(student=student).aggregate(avg=Avg("percentage"))["avg"] or 0,
    }


def recommend_courses(student, context=None, limit=3):
    """Rank unpublished-to-student courses with TF-IDF over real learner signals."""
    context = context or student_context(student)
    catalog = list(
        Course.objects.filter(status="published")
        .exclude(id__in=context["enrolled_course_ids"])
        .select_related("instructor")
    )
    if not catalog:
        return []
    query = " ".join(
        context["interests"]
        + [context["goal"]]
        + [topic for topic, _ in context["weak_topics"]]
        + context["completed_lesson_titles"][:5]
    ).strip()
    documents = [
        " ".join(
            [course.title, course.category, course.description, " ".join(course.tags or [])]
        )
        for course in catalog
    ]
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1)
        matrix = vectorizer.fit_transform(documents + [query or "learning"])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).flatten()
        ranked = sorted(zip(catalog, scores), key=lambda pair: pair[1], reverse=True)
    except Exception:
        ranked = [(course, 0.0) for course in catalog]
    results = []
    for course, score in ranked[:limit]:
        overlap = [
            token
            for token in set(re.findall(r"[a-z]{4,}", query.lower()))
            if token in (course.title + " " + course.description + " " + " ".join(course.tags or [])).lower()
        ]
        reason_bits = []
        if overlap:
            reason_bits.append(f"matches your interest in {', '.join(sorted(overlap)[:3])}")
        if context["weak_topics"]:
            reason_bits.append(f"helps close gaps in {context['weak_topics'][0][0]}")
        if not reason_bits:
            reason_bits.append("extends your current learning path")
        results.append(
            {
                "course": course,
                "score": round(float(score), 3),
                "reason": "Recommended because it " + " and ".join(reason_bits) + ".",
            }
        )
    return results


def recommend_learning_path(student, context=None):
    context = context or student_context(student)
    path = []
    done_lessons = set(context["completed_lesson_titles"])
    enrollments = student.enrollments.filter(status="active").select_related("course").prefetch_related("course__modules__lessons")
    for enrollment in enrollments:
        for module in enrollment.course.modules.all():
            for lesson in module.lessons.all():
                if lesson.title not in done_lessons and not LessonProgress.objects.filter(
                    enrollment=enrollment, lesson=lesson, completed=True
                ).exists():
                    path.append(
                        {
                            "course": enrollment.course.title,
                            "course_slug": enrollment.course.slug,
                            "module": module.title,
                            "lesson": lesson.title,
                            "url": lesson.get_absolute_url(),
                        }
                    )
            if len([item for item in path if item["course"] == enrollment.course.title]) >= 3:
                break
    return path[:8]


def generate_recommendations(student):
    """Rebuild actionable recommendations from live academic data."""
    context = student_context(student)
    previous = {
        (item.kind, item.topic, item.course_id): (item.is_dismissed, item.is_completed)
        for item in LearningRecommendation.objects.filter(student=student)
    }
    LearningRecommendation.objects.filter(student=student).delete()
    created = []
    for rank, (topic, score) in enumerate(context["weak_topics"][:3], start=1):
        created.append(
            LearningRecommendation.objects.create(
                student=student,
                kind="review",
                topic=topic,
                title=f"Revise {topic}",
                description=f"Your topic mastery in {topic} is {score}%. Revisit the relevant lesson notes and worked examples.",
                reason=f"Derived from {context['exams_taken']} evaluated examination attempt(s) and graded submissions.",
                priority=1,
                score=100 - score,
            )
        )
        created.append(
            LearningRecommendation.objects.create(
                student=student,
                kind="practice",
                topic=topic,
                title=f"Practice: {topic}",
                description=f"Generate a short practice set on {topic} in the AI assistant and retry the related quiz.",
                reason="Targeted practice improves weak areas identified by objective scoring.",
                priority=2,
                score=100 - score,
            )
        )
        if rank == 1:
            break
    for item in recommend_courses(student, context):
        created.append(
            LearningRecommendation.objects.create(
                student=student,
                kind="resource",
                topic=item["course"].category,
                title=f"Explore {item['course'].title}",
                description=f"{item['reason']} Level: {item['course'].get_level_display()}.",
                reason="TF-IDF similarity between your interests, goals and course content.",
                score=item["score"] * 100,
                priority=3,
                course=item["course"],
                resource_url=item["course"].get_absolute_url(),
            )
        )
    path = recommend_learning_path(student, context)
    if path:
        next_step = path[0]
        created.append(
            LearningRecommendation.objects.create(
                student=student,
                kind="path",
                topic=next_step["course"],
                title=f"Next: {next_step['lesson']}",
                description=f"Continue {next_step['course']} - module {next_step['module']}.",
                reason="Sequenced from your incomplete lessons and current enrollments.",
                priority=4,
                resource_url=next_step["url"],
            )
        )
    for gap in context["assignment_gaps"]:
        maximum = float(gap["assignment__max_points"] or 100)
        if maximum and float(gap["grade"] or 0) / maximum < 0.7:
            created.append(
                LearningRecommendation.objects.create(
                    student=student,
                    kind="assignment",
                    topic=gap["assignment__title"],
                    title=f"Improve: {gap['assignment__title']}",
                    description=f"You scored {gap['grade']}/{maximum}. Review teacher feedback and resubmit where allowed.",
                    reason="Based on your graded assignment performance.",
                    priority=5,
                    score=round(100 - float(gap["grade"]) / maximum * 100, 1),
                )
            )
    for item in created:
        state = previous.get((item.kind, item.topic, item.course_id))
        if state:
            item.is_dismissed, item.is_completed = state
            item.save(update_fields=["is_dismissed", "is_completed", "updated_at"])
    return created


def _keyword_family(text):
    lowered = (text or "").lower()
    scores = {name: sum(1 for token in name.split() if token in lowered) for name in CONCEPT_LIBRARY}
    best = max(scores, key=scores.get)
    return best if scores[best] else None


def _external_completion(prompt, system):
    if not getattr(settings, "ENABLE_EXTERNAL_AI", False) or not settings.OPENAI_API_KEY:
        return None
    payload = json.dumps(
        {
            "model": settings.OPENAI_MODEL,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": 0.4,
            "max_tokens": 500,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        settings.OPENAI_BASE_URL,
        data=payload,
        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.AI_REQUEST_TIMEOUT) as response:
            body = json.loads(response.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, KeyError, ValueError, OSError):
        return None


def explain_concept(topic, user=None):
    topic = strip_tags(topic or "").strip()[:200] or "the chosen topic"
    family = _keyword_family(topic)
    enhanced = _external_completion(
        f"Explain {topic} to a learner in clear, concise language with one example.",
        "You are a patient educational tutor. Be accurate and concise.",
    )
    if enhanced:
        return {"topic": topic, "definition": enhanced, "points": [], "example": "", "tip": "", "source": "ai-api"}
    entry = CONCEPT_LIBRARY.get(family or "")
    if entry:
        return {"topic": topic, **entry, "source": "knowledge-base"}
    related = []
    if user:
        related = list(
            Lesson.objects.filter(module__course__enrollments__student=user, title__icontains=topic[:30])
            .select_related("module__course")
            .values_list("title", "module__course__title")[:3]
        )
    related_text = "; ".join(f"{title} ({course})" for title, course in related)
    return {
        "topic": topic,
        "definition": f"{topic} is a topic in your learning programme. Break it into smaller ideas, learn the vocabulary, then apply each idea to a worked problem.",
        "points": ["Identify the key terms and definitions.", "Study one worked example step by step.", "Explain the idea back in your own words."],
        "example": related_text or "Create a small example and solve it without looking at your notes.",
        "tip": "Use active recall: close your notes and attempt to reconstruct the idea from memory.",
        "source": "knowledge-base",
    }


def generate_practice_questions(topic, count=3, user=None):
    topic = strip_tags(topic or "").strip()[:120] or "General studies"
    family = _keyword_family(topic)
    templates = {
        "python": [
            ("Which Python structure stores key-value pairs?", ["List", "Dictionary", "Tuple", "Set"], 1),
            ("What does a Python function definition begin with?", ["class", "def", "import", "return"], 1),
            ("Which operator checks equality in Python?", ["=", "==", "=>", "is not"], 1),
        ],
        "algebra": [
            ("Solve for x: 3x + 4 = 19", ["3", "5", "7", "9"], 1),
            ("Which expression is a quadratic?", ["2x + 1", "x^2 + 3x + 2", "5/x", "7"], 1),
            ("What is the factorised form of x^2 - 9?", ["(x-3)(x+3)", "(x-9)(x+1)", "x(x-9)", "(x+3)^2"], 0),
        ],
        "calculus": [
            ("What is the derivative of x^3?", ["3x^2", "x^2", "3x", "x^4"], 0),
            ("An integral primarily measures...", ["slope", "area under a curve", "a limit", "a derivative"], 1),
            ("The derivative of a constant is...", ["1", "the constant", "0", "undefined"], 2),
        ],
        "physics": [
            ("Which law relates force, mass and acceleration?", ["F = ma", "E = mc^2", "V = IR", "PV = nRT"], 0),
            ("The SI unit of energy is the...", ["Watt", "Joule", "Newton", "Pascal"], 1),
            ("Acceleration is measured in...", ["m/s", "m/s^2", "kg", "N"], 1),
        ],
        "biology": [
            ("Which organelle produces most ATP?", ["Ribosome", "Mitochondrion", "Nucleus", "Golgi body"], 1),
            ("The basic unit of life is the...", ["Atom", "Cell", "Molecule", "Tissue"], 1),
            ("Photosynthesis converts light energy into...", ["Protein", "Glucose", "Lipid", "DNA"], 1),
        ],
        "statistics": [
            ("Which measure is most affected by an outlier?", ["Median", "Mean", "Mode", "Range"], 1),
            ("Correlation implies...", ["causation always", "association only", "no relationship", "a perfect line"], 1),
            ("A 95% confidence interval means...", ["95% of data are in it", "we are 95% confident it contains the parameter", "the mean is 95", "it is always correct"], 1),
        ],
        "history": [
            ("A primary source is...", ["a textbook", "an eyewitness account", "a modern summary", "a documentary"], 1),
            ("Historians establish chronology using...", ["a timeline", "an opinion poll", "a map legend", "a graph"], 0),
            ("Which question addresses consequence?", ["What happened first?", "Why did it happen?", "What changed afterwards?", "Who wrote it?"], 2),
        ],
    }
    bank = templates.get(family or "", [])
    questions = []
    for index in range(max(1, min(count, 8))):
        if index < len(bank):
            text, options, correct = bank[index]
        else:
            text = f"Which statement best describes {topic}?"
            options = [
                f"It can be analysed using evidence and clear definitions",
                f"It has no practical relevance",
                f"It is only memorised, never applied",
                f"It cannot be studied systematically",
            ]
            correct = 0
        questions.append(
            {
                "id": index + 1,
                "question": text if bank else f"{text} (Focus: {topic})",
                "options": [{"label": chr(65 + i), "text": option} for i, option in enumerate(options)],
                "correct_label": chr(65 + correct),
                "topic": topic,
            }
        )
    return questions


def detect_intent(prompt):
    text = prompt.lower() if isinstance(prompt, str) else ""
    if re.search(r"\b(explain|what is|define|understand|teach|why)\b", text):
        return "explain"
    if re.search(r"\b(practice|quiz me|questions|exercise|drill)\b", text):
        return "practice"
    if re.search(r"\b(course|resource|recommend|suggest|material)\b", text):
        return "resource"
    if re.search(r"\b(revise|revision|weak|gap|improve|retest)\b", text):
        return "revision"
    if re.search(r"\b(path|next|plan|roadmap|continue)\b", text):
        return "path"
    return "general"


def clean_prompt(prompt, intent):
    text = re.sub(
        r"\b(explain|what is|define|teach me|tell me about|practice|questions on|quiz me on|recommend|suggest|revise|revision of|next step in|learning path for)\b",
        " ",
        prompt.lower() if isinstance(prompt, str) else "",
    )
    text = re.sub(r"[?.!,]", " ", text)
    return " ".join(text.split())[:120] or "General studies"


def ask_assistant(user, prompt, course_id=None):
    intent = detect_intent(prompt)
    topic = clean_prompt(prompt, intent)
    payload = {}
    if intent == "explain":
        explanation = explain_concept(topic, user)
        payload = {"explanation": explanation}
        answer = f"**{explanation['definition']}**\n\n" + "\n".join(f"- {point}" for point in explanation["points"])
        if explanation.get("example"):
            answer += f"\n\nExample: {explanation['example']}"
        if explanation.get("tip"):
            answer += f"\n\nStudy tip: {explanation['tip']}"
        suggestions = [f"Generate practice questions on {topic}"]
    elif intent == "practice":
        questions = generate_practice_questions(topic, 3, user)
        payload = {"questions": questions}
        answer = f"Here are {len(questions)} practice questions on {topic}: " + ", ".join(
            f"{index + 1}. {item['question']}" for index, item in enumerate(questions)
        )
        suggestions = [f"Explain {topic}"]
    elif intent == "resource":
        if getattr(user, "role", None) == "student":
            ranked = recommend_courses(user, limit=3)
            payload = {
                "courses": [
                    {"title": item["course"].title, "url": item["course"].get_absolute_url(), "reason": item["reason"]}
                    for item in ranked
                ]
            }
            answer = "Based on your progress: " + (
                "; ".join(f"{item['course'].title} - {item['reason']}" for item in ranked)
                if ranked
                else "You are enrolled in every published course; ask your teacher about advanced material."
            )
        else:
            courses = Course.objects.filter(status="published")[:5]
            payload = {"courses": [{"title": course.title, "url": course.get_absolute_url()} for course in courses]}
            answer = "Available published courses: " + ", ".join(course.title for course in courses)
        suggestions = [f"Build a revision plan for {topic}"]
    elif intent == "revision":
        if getattr(user, "role", None) == "student":
            context = student_context(user)
            payload = {"weak_topics": context["weak_topics"], "mastery": context["mastery"]}
            answer = (
                "Your weakest areas are: "
                + ", ".join(f"{name} ({score}%)" for name, score in context["weak_topics"][:4])
                if context["weak_topics"]
                else "No scored gaps yet - complete an examination to unlock personalised revision topics."
            )
        else:
            answer = "Revision analytics are available to students after they complete examinations."
        suggestions = [f"Generate practice questions on {topic}"]
    elif intent == "path":
        if getattr(user, "role", None) == "student":
            path = recommend_learning_path(user)
            payload = {"path": path}
            answer = (
                "Suggested next steps: "
                + "; ".join(f"{item['course']}: {item['lesson']}" for item in path[:5])
                if path
                else "You have completed every available lesson in your active courses."
            )
        else:
            answer = "Learning paths are generated for enrolled students."
        suggestions = ["Recommend a course"]
    else:
        answer = (
            "I can explain concepts, create practice questions, recommend courses, identify revision topics and plan "
            "your next lessons. Ask me something like 'Explain calculus' or 'What should I revise?'."
        )
        suggestions = ["Explain a concept", "Generate practice questions", "Recommend a course"]
    AIInteraction.objects.create(user=user, prompt=prompt, response=answer, intent=intent, payload=payload)
    return {"intent": intent, "answer": answer, "topic": topic, "payload": payload, "suggestions": suggestions}
