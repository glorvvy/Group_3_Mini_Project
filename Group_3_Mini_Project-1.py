#=======================UNIVERSITY ACADEMIC RECORDS SYSTEM==============================
"""
University Academic Records System.

A program that lets staff manage departments, courses, students and results, and lets students enroll in courses and check
their own results/GPA. Includes a small pandas/matplotlib analyticslayer for producing dean-facing reports and charts.
"""

import sys

# Used by masked_input() below to read passwords one keystroke at a time
# without echoing the real characters to the screen. 
try:
    import msvcrt
    _IS_WINDOWS = True
except ImportError:
    import termios
    import tty
    _IS_WINDOWS = False

from functools import wraps
from contextlib import contextmanager

class SemesterNotActiveError(Exception):
    """Raised when an action (e.g. creating an enrollment) is attempted
    against a Semester that has been marked as no longer active."""
    pass

def active_semester_only(func):
    """Decorator that blocks a function from running unless one of its
    arguments is an active Semester. Used on Enrollment.__init__ so
    students can't be enrolled into a closed/past semester."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        semester = None
        for arg in args:
            if isinstance(arg, Semester):
                semester = arg
                break
        if semester and not semester.is_active:
            raise SemesterNotActiveError("Semester is not active.")
        return func(*args, **kwargs)
    return wrapper

@contextmanager
def result_entry_session(user, course):
    """Context manager that prints a 'locked'/'unlocked' message around a
    block of result-entry code, simulating a lock on a course's result
    sheet while a staff member is entering scores for it."""
    print(f"{user} locked {course.code} result sheet.")
    try:
        yield
    finally:
        print(f"{course.code} result sheet unlocked.")

class Semester:
    """Represents a single academic semester (e.g. 2025/2026 Semester 1)
    and whether it is currently open (`is_active`) for enrollments."""

    def __init__(self, year, number, is_active=True):
        self.year = year
        self.number = number
        self.is_active = is_active

class Department:
    """A university department, identified by name, with a head of
    department. Departments own courses and have students/staff
    assigned to them."""

    def __init__(self, name, head):
        self.name = name
        self.head = head

class University:
    """Top-level container for the whole system: holds every student,
    staff member, department and course, and provides lookup/reporting
    helpers used throughout the menus."""

    def __init__(self, name):
        self.name = name
        self.students = {}
        self.staff = {}
        self.departments = {}   # name -> Department
        self.courses = {}       # code -> Course

    def add_student(self, student):
        """Registers a Student in the university, keyed by matric number."""
        self.students[student.matric_no] = student

    def find_student(self, matric_no):
        """Returns the Student with this matric number, or None if not found."""
        return self.students.get(matric_no)

    def add_staff(self, staff):
        """Registers a Staff member in the university, keyed by staff ID."""
        self.staff[staff.staff_id] = staff

    def find_staff(self, staff_id):
        """Returns the Staff member with this staff ID, or None if not found."""
        return self.staff.get(staff_id)

    def add_department(self, department):
        """Registers a Department in the university, keyed by its name."""
        self.departments[department.name] = department

    def add_course(self, course):
        """Registers a Course in the university, keyed by its course code."""
        self.courses[course.code] = course

    def display_all_students(self):
        """Prints a one-line summary (name, matric, level, department)
        for every registered student."""
        if not self.students:
            print("No records found.")
            return
        for student in self.students.values():
            print(f"{student.name} | {student.matric_no} | Level {student.level} | "
                  f"{student.department.name}")

    def all_results(self):
        """Flat list of every Result recorded for every student in the university."""
        results = []
        for student in self.students.values():
            results.extend(student.results)
        return results

    def display_department_records(self):
        """Prints, for every department, its head, its students (with
        matric/level) and its courses (with code/name/units)."""
        if not self.departments:
            print("No departments found.")
            return
        for dept in self.departments.values():
            dept_students = [s for s in self.students.values() if s.department.name == dept.name]
            dept_courses = [c for c in self.courses.values() if c.department.name == dept.name]
            print(f"--- {dept.name} (Head: {dept.head}) ---")
            print(f"Students: {len(dept_students)}")
            for s in dept_students:
                print(f"   {s.name} | {s.matric_no} | Level {s.level}")
            print(f"Courses: {len(dept_courses)}")
            for c in dept_courses:
                print(f"   {c.code} - {c.name} ({c.credit_units} units)")


class Staff:
    """A staff/lecturer account that can log in and manage records."""

    def __init__(self, name, staff_id, password, department):
        self.name = name
        self.staff_id = staff_id
        self.password = password
        self.department = department

class Student:
    """A student account: personal/academic info, plus the running lists
    of results, carryover courses, and course enrollments."""

    def __init__(self, name, matric_no, department, level, password):
        self.name = name
        self.matric_no = matric_no
        self.department = department
        self.level = level
        self.password = password
        self.results = []
        self.carryovers = []
        self.enrollments = []

    def add_result(self, result):
        """Appends a new Result to this student's result history."""
        self.results.append(result)

    def add_enrollment(self, enrollment):
        """Appends a new Enrollment to this student's course list."""
        self.enrollments.append(enrollment)

    @property
    def cgpa(self):
        """Cumulative GPA across every recorded result, weighted by each
        course's credit units. Returns 0 if no results exist yet."""
        if not self.results:
            return 0
        points = 0
        units = 0
        for result in self.results:
            cu = result.enrollment.course.credit_units
            points += result.grade_point * cu
            units += cu
        return round(points / units, 2)

    def check_progression(self):
        """Works out (and caches into self.carryovers) which courses the
        student needs to retake, then returns a status string: whether
        they must repeat the level, are promoted, have graduated, or
        still have carryover courses to clear."""
        self.carryovers = []
        for result in self.results:
            if result.grade in ["E", "F"]:
                self.carryovers.append(result.enrollment.course)

        if self.cgpa < 2.0:
            return f"REPEAT {self.level} LEVEL (CGPA={self.cgpa})"

        if not self.carryovers:
            if self.level < 500:
                return f"PROMOTED TO {self.level + 100} LEVEL"
            return "GRADUATED"

        return f"HAS {len(self.carryovers)} CARRYOVER COURSE(S)"

class UndergraduateStudent(Student):
    """A Student subtype for undergraduates. Currently behaves exactly
    like Student; kept as a distinct class so undergraduate-only rules
    can be added later without touching the base Student class."""
    pass

class Course:
    """A course offered by a department in a given semester, with a
    unique code, display name and credit unit weight."""

    def __init__(self, code, name, credit_units, semester, department):
        self.code = code
        self.name = name
        self.credit_units = credit_units
        self.semester = semester
        self.department = department

class Enrollment:
    """Links a Student to a Course for a specific Semester, and tracks
    the attendance component of that student's score for the course.
    Creation is blocked (via @active_semester_only) if the semester has
    already been closed."""

    @active_semester_only
    def __init__(self, student, course, semester):
        self.student = student
        self.course = course
        self.semester = semester
        self._attendance_score = 0

    @property
    def attendance_score(self):
        """The recorded attendance score (0-30) for this enrollment."""
        return self._attendance_score

    @attendance_score.setter
    def attendance_score(self, value):
        """Sets the attendance score, rejecting anything outside 0-30."""
        if not 0 <= value <= 30:
            raise ValueError("Attendance must be 0-30")
        self._attendance_score = value

class Result:
    """The recorded outcome of one Enrollment: an exam score (0-70) that,
    combined with the enrollment's attendance score, produces a total
    score, letter grade and grade point."""

    def __init__(self, enrollment, exam_score):
        if not 0 <= exam_score <= 70:
            raise ValueError("Exam must be 0-70")
        self.enrollment = enrollment
        self.exam_score = exam_score

    @property
    def total_score(self):
        """Exam score plus attendance score."""
        return self.exam_score + self.enrollment.attendance_score

    @property
    def grade(self):
        """Letter grade (A-F) derived from the total score."""
        s = self.total_score
        if s >= 70: return "A"
        if s >= 60: return "B"
        if s >= 50: return "C"
        if s >= 45: return "D"
        if s >= 40: return "E"
        return "F"

    @property
    def grade_point(self):
        """Numeric grade point (0-5) corresponding to the letter grade."""
        return {"A":5,"B":4,"C":3,"D":2,"E":1,"F":0}[self.grade]

    @property
    def is_retake(self):
        """True if this result's course code already appears earlier
        in the student's result history (i.e. this is a re-sit)."""
        student = self.enrollment.student
        code = self.enrollment.course.code
        for earlier in student.results:
            if earlier is self:
                break
            if earlier.enrollment.course.code == code:
                return True
        return False

    def to_dict(self):
        """Flattens this result (plus its student/course/semester context)
        into a single dict, suitable for building a pandas DataFrame row."""
        student = self.enrollment.student
        course = self.enrollment.course
        semester = self.enrollment.semester
        return {
            "matric_no": student.matric_no,
            "student_name": student.name,
            "course_code": course.code,
            "course_name": course.name,
            "credit_units": course.credit_units,
            "attendance_score": self.enrollment.attendance_score,
            "exam_score": self.exam_score,
            "total_score": self.total_score,
            "grade": self.grade,
            "grade_point": self.grade_point,
            "semester": f"{semester.year} Semester {semester.number}",
            "is_retake": self.is_retake,
        }

class GPACalculator:
    """Stateless helper for computing a student's GPA from their result
    history (kept separate from Student for a cleaner separation of
    concerns / easier testing)."""

    def results_for_student(self, student):
        """Yields each Result belonging to the given student."""
        for result in student.results:
            yield result

    def calculate_gpa(self, student):
        """Computes credit-unit-weighted GPA across the student's results.
        Returns 0 if the student has no results yet."""
        points = units = 0
        for result in self.results_for_student(student):
            cu = result.enrollment.course.credit_units
            points += result.grade_point * cu
            units += cu
        return round(points / units, 2) if units else 0


# ============================================================================
# ANALYTICS LAYER  (Pandas + Matplotlib)
# ============================================================================
# A dean-facing reporting layer built on top of the OOP model above.
# Nothing in this section mutates Student/Result/Course objects — it only
# reads from them, via Result.to_dict(), to build a DataFrame for analysis.

import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # headless backend: charts are saved to file, not shown on screen
import matplotlib.pyplot as plt

REPORTS_DIR = "reports"


def _ensure_reports_dir():
    """Creates the reports/ output folder if it doesn't already exist."""
    os.makedirs(REPORTS_DIR, exist_ok=True)


# ----------------------------------------------------------------------------
# A — Export Results to CSV
# ----------------------------------------------------------------------------

def export_results_csv(all_results, path=os.path.join(REPORTS_DIR, "results.csv")):
    """Builds a DataFrame from a list of Result objects (via to_dict()) and
    saves it to `path` as CSV. Returns the DataFrame for any further use."""
    _ensure_reports_dir()
    df = pd.DataFrame([r.to_dict() for r in all_results])
    df.to_csv(path, index=False)
    print(f"Exported {len(df)} result(s) to {path}")
    return df


# ----------------------------------------------------------------------------
# B — Clean & Feature Engineering
# ----------------------------------------------------------------------------

def clean_results_df(df):
    """Coerces numeric columns, fills missing scores with 0, and adds the
    performance_band and weighted_score feature columns. Returns a new,
    cleaned DataFrame (does not mutate the input in place)."""
    df = df.copy()

    numeric_cols = ["exam_score", "attendance_score", "total_score",
                     "grade_point", "credit_units"]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    score_cols = ["exam_score", "attendance_score", "total_score"]
    df[score_cols] = df[score_cols].fillna(0)

    def _band(total):
        if total >= 70:
            return "Distinction"
        if total >= 60:
            return "Credit"
        if total >= 50:
            return "Pass"
        return "Fail"

    df["performance_band"] = df["total_score"].apply(_band)
    df["weighted_score"] = df["grade_point"] * df["credit_units"]

    return df


def gpa_crosscheck(df):
    """Groups by matric_no and computes sum(weighted_score) / sum(credit_units)
    per student. This is the DataFrame-side equivalent of GPACalculator's GPA,
    and should match it for any student with no missing/garbled score data."""
    summary = (
        df.groupby(["matric_no", "student_name"])
        .apply(lambda g: pd.Series({
            "weighted_gpa": round(g["weighted_score"].sum() / g["credit_units"].sum(), 2)
                            if g["credit_units"].sum() else 0.0
        }), include_groups=False)
        .reset_index()
    )
    return summary


# ----------------------------------------------------------------------------
# C — Analytics & Charts
# ----------------------------------------------------------------------------

def plot_grade_distribution(df, path=os.path.join(REPORTS_DIR, "grade_distribution.png")):
    """Bar chart: count of each performance_band across all results."""
    _ensure_reports_dir()
    band_order = ["Distinction", "Credit", "Pass", "Fail"]
    counts = df["performance_band"].value_counts().reindex(band_order, fill_value=0)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(counts.index, counts.values, color=["#2e7d32", "#1565c0", "#f9a825", "#c62828"])
    ax.set_title("Result Distribution Across All Courses")
    ax.set_xlabel("Performance Band")
    ax.set_ylabel("Number of Results")
    for i, v in enumerate(counts.values):
        ax.text(i, v, str(v), ha="center", va="bottom")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    print(f"Saved grade distribution chart to {path}")


def plot_failure_by_course(df, path=os.path.join(REPORTS_DIR, "failure_by_course.png"), top_n=5):
    """Computes % of results scoring below 50 per course, then bar-charts
    the top-N highest failure-rate courses."""
    _ensure_reports_dir()

    def _failure_rate(g):
        return round((g["total_score"] < 50).mean() * 100, 1)

    failure_rates = (
        df.groupby(["course_code", "course_name"])
        .apply(_failure_rate, include_groups=False)
        .rename("failure_rate_pct")
        .reset_index()
        .sort_values("failure_rate_pct", ascending=False)
    )

    top = failure_rates.head(top_n)
    labels = top["course_code"]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(labels, top["failure_rate_pct"], color="#c62828")
    ax.set_title("Courses With Highest Failure Rate")
    ax.set_xlabel("Course Code")
    ax.set_ylabel("Failure Rate (%)")
    for i, v in enumerate(top["failure_rate_pct"]):
        ax.text(i, v, f"{v}%", ha="center", va="bottom")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    print(f"Saved failure-by-course chart to {path}")

    return failure_rates


def plot_attendance_vs_score(df, path=os.path.join(REPORTS_DIR, "attendance_vs_score.png")):
    """Scatter plot of attendance_score (x) vs exam_score (y), with a
    horizontal dashed reference line at y=50."""
    _ensure_reports_dir()

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(df["attendance_score"], df["exam_score"], alpha=0.6, color="#1565c0")
    ax.axhline(y=50, color="red", linestyle="--", label="Exam Score = 50")
    ax.set_title("Does Attendance Predict Exam Score?")
    ax.set_xlabel("Attendance Score")
    ax.set_ylabel("Exam Score")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    print(f"Saved attendance-vs-score chart to {path}")


def print_summary_stats(df):
    """Prints the dean-facing summary: overall pass rate, the course with the
    highest failure rate, the student with the highest weighted GPA, and the
    total number of retake records."""
    pass_rate = round((df["total_score"] >= 50).mean() * 100, 1)

    failure_rates = (
        df.groupby(["course_code", "course_name"])
        .apply(lambda g: (g["total_score"] < 50).mean() * 100, include_groups=False)
        .rename("failure_rate_pct")
        .reset_index()
        .sort_values("failure_rate_pct", ascending=False)
    )
    worst_course = failure_rates.iloc[0] if not failure_rates.empty else None

    gpa_summary = gpa_crosscheck(df)
    top_student = (
        gpa_summary.sort_values("weighted_gpa", ascending=False).iloc[0]
        if not gpa_summary.empty else None
    )

    retake_count = int(df["is_retake"].sum())

    print("===== DEAN'S SUMMARY =====")
    print(f"Overall pass rate: {pass_rate}%")
    if worst_course is not None:
        print(f"Course with highest failure rate: {worst_course['course_code']} "
              f"({worst_course['course_name']}) — {round(worst_course['failure_rate_pct'], 1)}%")
    else:
        print("Course with highest failure rate: N/A (no results)")
    if top_student is not None:
        print(f"Student with highest weighted GPA: {top_student['student_name']} "
              f"({top_student['matric_no']}) — GPA {top_student['weighted_gpa']}")
    else:
        print("Student with highest weighted GPA: N/A (no results)")
    print(f"Total number of retake records: {retake_count}")
    print("==========================")


def run_full_analytics(all_results):
    """Convenience entry point: export -> clean -> chart -> summarize.
    Call this from the staff menu (or directly) once results exist."""
    if not all_results:
        print("No results recorded yet — nothing to analyze.")
        return None

    raw_df = export_results_csv(all_results)
    df = clean_results_df(raw_df)

    plot_grade_distribution(df)
    plot_failure_by_course(df)
    plot_attendance_vs_score(df)
    print_summary_stats(df)

    return df


# ----------------------------------------------------------------------------
# D — Insight Question (Written Answer)
# ----------------------------------------------------------------------------
"""
Q: Based on the attendance vs exam score scatter plot, does the data suggest
   attendance improves exam performance? Identify one course where this
   pattern breaks down, and suggest a reason why.

A: Based on the attendance vs. exam score scatter plot, the data suggests a moderate
   positive relationship between attendance and exam performance. Students with
   higher attendance generally achieved higher exam scores, indicating that attending
   classes may contribute to better academic performance. However, the relationship is
   not perfect, as several students with high attendance still scored below 50, while
   some students with lower attendance obtained good scores. 
   
   
   One course where this pattern appears to break down is DRA 101, where some students with 
   relatively low attendance still performed well despite the course having the highest failure 
   rate. This could be because those students engaged in independent study, had prior
   knowledge of the course content, or prepared effectively before the examination.
   Therefore, while attendance appears to improve performance overall, it is only one
   of several factors influencing students' exam results.
     
"""


def ask_repeat(prompt="Do this again?"):
    """Asks the user a yes/no question and returns True/False.
    Used to let staff/student actions loop until the user chooses to stop,
    instead of forcing them back to the main menu after every single entry."""
    while True:
        choice = input(f"{prompt} (y/n): ").strip().lower()
        if choice in ("y", "yes"):
            return True
        if choice in ("n", "no"):
            return False
        print("Please enter y or n.")


def masked_input(prompt="Password: "):
    """Reads a line of input one keystroke at a time, printing '*' on
    screen instead of the real character (like a typical password box),
    and returns the full string once Enter is pressed. Backspace removes
    the last typed character. If the terminal doesn't support raw
    keystroke reading (e.g. input isn't a real interactive console),
    falls back to a normal, unmasked input() so the program still works.
    """
    print(prompt, end="", flush=True)
    password = ""

    try:
        if _IS_WINDOWS:
            # Windows: read raw keystrokes via msvcrt, one byte at a time.
            while True:
                ch = msvcrt.getch()
                if ch in (b"\r", b"\n"):
                    print("")
                    break
                elif ch == b"\x08":  # Backspace
                    if password:
                        password = password[:-1]
                        print("\b \b", end="", flush=True)
                elif ch == b"\x03":  # Ctrl+C
                    raise KeyboardInterrupt
                else:
                    try:
                        char = ch.decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                    password += char
                    print("*", end="", flush=True)
        else:
            # Mac/Linux: temporarily switch the terminal to raw mode so
            # we can read and react to each keystroke before it's echoed.
            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)
            try:
                tty.setraw(fd)
                while True:
                    ch = sys.stdin.read(1)
                    if ch in ("\r", "\n"):
                        print("")
                        break
                    elif ch == "\x7f":  # Backspace
                        if password:
                            password = password[:-1]
                            print("\b \b", end="", flush=True)
                    elif ch == "\x03":  # Ctrl+C
                        raise KeyboardInterrupt
                    else:
                        password += ch
                        print("*", end="", flush=True)
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    except Exception:
        # Not a real interactive terminal (e.g. piped/redirected input) —
        # fall back to a plain prompt rather than crashing.
        return input()

    return password


def get_name_input(prompt):
    """Prompts for a person/department/course NAME and keeps asking until
    the input is a non-empty string containing only letters, spaces,
    hyphens or apostrophes (e.g. no numbers or symbols allowed)."""
    while True:
        value = input(prompt).strip()
        if not value:
            print("This field cannot be empty. Please enter a valid name.")
            continue
        if not all(ch.isalpha() or ch in " -'" for ch in value):
            print("Names can only contain letters, spaces, hyphens and apostrophes.")
            continue
        return value


def get_text_input(prompt):
    """Prompts for a general text/ID field (matric numbers, staff IDs,
    course codes, etc.) and keeps asking until the input is a non-empty
    string."""
    while True:
        value = input(prompt).strip()
        if not value:
            print("This field cannot be empty. Please try again.")
            continue
        return value


def get_password_input(prompt):
    """Prompts for a password (masked with '*' as it's typed) and keeps
    asking until it is at least 8 characters long."""
    while True:
        value = masked_input(prompt)
        if len(value) < 8:
            print("Password must be at least 8 characters long. Please try again.")
            continue
        return value


def get_level():
    """Prompts for a student's level and keeps asking until it is one
    of 100, 200, 300, 400 or 500."""
    while True:
        try:
            level = int(input("Level (100-500): "))
            if level not in [100,200,300,400,500]:
                raise ValueError
            return level
        except ValueError:
            print("Enter 100 - 500")

def get_units():
    """Prompts for a course's credit units and keeps asking until it is
    a whole number between 1 and 6."""
    while True:
        try:
            x = int(input("Credit Units (1-6): "))
            if not 1 <= x <= 6:
                raise ValueError
            return x
        except ValueError:
            print("Units must be 1-6")

def get_attendance():
    """Prompts for an attendance score and keeps asking until it is a
    whole number between 0 and 30."""
    while True:
        try:
            x = int(input("Attendance (0-30): "))
            if not 0 <= x <= 30:
                raise ValueError
            return x
        except ValueError:
            print("Attendance must be 0-30")

def get_exam():
    """Prompts for an exam score and keeps asking until it is a whole
    number between 0 and 70."""
    while True:
        try:
            x = int(input("Exam (0-70): "))
            if not 0 <= x <= 70:
                raise ValueError
            return x
        except ValueError:
            print("Exam must be 0-70")

def print_student_record(student):
    """Prints a full record for one student: personal details, every
    result recorded so far, GPA/CGPA, and their progression status."""
    calc = GPACalculator()

    print("===== STUDENT RECORD =====")
    print("Name:", student.name)
    print("Matric:", student.matric_no)
    print("Level:", student.level)
    print("Department:", student.department.name)

    if not student.results:
        print("No results recorded yet.")
    for result in student.results:
        print(f"{result.enrollment.course.code} | {result.total_score} | {result.grade}")

    print("GPA:", calc.calculate_gpa(student))
    print("CGPA:", student.cgpa)

    progression = student.check_progression()
    if student.carryovers:
        print("Courses To Rewrite:")
        for course in student.carryovers:
            print(f"- {course.code} ({course.name})")

    print(progression)


# ============================================================================
# STAFF ACTIONS
# ============================================================================

def staff_add_student(university):
    """Staff creates a new student account, including a login password."""
    while True:
        _staff_add_student_once(university)
        if not ask_repeat("Add another student?"):
            break


def _staff_add_student_once(university):
    """Runs a single 'add student' interaction: pick a department,
    collect the new student's details, and save the record."""
    print("Available departments:")
    for d in university.departments.values():
        print(f"   - {d.name}")
    dept_name = get_text_input("Assign to department: ")
    department = university.departments.get(dept_name)
    if not department:
        print("No such department. Add it first.")
        return

    name = get_name_input("Student Name: ")
    matric = get_text_input("Matric Number: ")
    if university.find_student(matric):
        print("A student with that matric number already exists.")
        return
    password = get_password_input("Set a password for this student: ")
    level = get_level()

    student = UndergraduateStudent(name, matric, department, level, password)
    university.add_student(student)
    print("Student record added successfully.")


def staff_add_department(university):
    """Repeatedly prompts for a department name/head and adds it, until
    the user chooses not to add another."""
    while True:
        name = get_name_input("Department Name: ")
        head = get_name_input("Department Head: ")
        university.add_department(Department(name, head))
        print("Department added successfully.")
        if not ask_repeat("Add another department?"):
            break


def staff_add_course(university):
    """Repeatedly runs the 'add course' flow until the user chooses not
    to add another course."""
    while True:
        _staff_add_course_once(university)
        if not ask_repeat("Add another course?"):
            break


def _staff_add_course_once(university):
    """Runs a single 'add course' interaction: pick the owning
    department, collect the course's code/name/units, and save it."""
    print("Available departments:")
    for d in university.departments.values():
        print(f"   - {d.name}")
    dept_name = get_text_input("Course belongs to department: ")
    department = university.departments.get(dept_name)
    if not department:
        print("No such department. Add it first.")
        return

    code = get_text_input("Course Code: ").upper()
    cname = get_name_input("Course Name: ")
    units = get_units()
    semester = Semester("2025/2026", 1, True)

    course = Course(code, cname, units, semester, department)
    university.add_course(course)
    print("Course added successfully.")


def staff_enter_result(university, staff):
    """Enter (or re-enter) attendance + exam scores for a course the student
    is already enrolled in. Only shows courses the student has enrolled for
    and doesn't already have a result for."""
    while True:
        _staff_enter_result_once(university, staff)
        if not ask_repeat("Enter another result?"):
            break


def _staff_enter_result_once(university, staff):
    """Runs a single 'enter result' interaction: look up the student,
    show their courses still awaiting a result, then record the
    attendance and exam scores for the chosen course."""
    matric = get_text_input("Student matric number: ")
    student = university.find_student(matric)
    if not student:
        print("Student not found.")
        return

    results_done = {r.enrollment.course.code for r in student.results}
    pending = [e for e in student.enrollments if e.course.code not in results_done]

    if not pending:
        if not student.enrollments:
            print("This student is not enrolled in any courses yet.")
        else:
            print("This student already has results for all enrolled courses.")
        return

    print(f"Courses {student.name} is enrolled in (awaiting result):")
    for e in pending:
        print(f"   - {e.course.code}: {e.course.name} ({e.course.credit_units} units)")
    code = get_text_input("Course code: ").upper()

    enrollment = next((e for e in pending if e.course.code == code), None)
    if not enrollment:
        print("Student is not enrolled in that course (or a result already exists for it).")
        return

    course = enrollment.course
    try:
        with result_entry_session(staff.name, course):
            enrollment.attendance_score = get_attendance()
            result = Result(enrollment, get_exam())
            student.add_result(result)
    except SemesterNotActiveError as e:
        print(f"Could not enter result: {e}")
        return

    print("Result recorded successfully.")


def staff_update_result(university):
    """Repeatedly runs the 'update result' flow until the user chooses
    not to update another result."""
    while True:
        _staff_update_result_once(university)
        if not ask_repeat("Update another result?"):
            break


def _staff_update_result_once(university):
    """Runs a single 'update result' interaction: look up the student,
    let staff pick one of their existing results, and overwrite its
    exam/attendance scores."""
    matric = get_text_input("Student matric number: ")
    student = university.find_student(matric)
    if not student:
        print("Student not found.")
        return
    if not student.results:
        print("This student has no results yet.")
        return

    for i, r in enumerate(student.results, start=1):
        print(f"   {i}. {r.enrollment.course.code} | total {r.total_score} | grade {r.grade}")
    try:
        idx = int(input("Choose a result number to update: "))
        result = student.results[idx - 1]
    except (ValueError, IndexError):
        print("Invalid choice.")
        return

    result.exam_score = get_exam()
    result.enrollment.attendance_score = get_attendance()
    print(f"Updated: {result.enrollment.course.code} | total {result.total_score} | grade {result.grade}")


def staff_search_student(university):
    """Looks up a student by matric number and prints their full record."""
    matric = get_text_input("Enter matric number: ")
    student = university.find_student(matric)
    if not student:
        print("Student not found.")
        return
    print_student_record(student)


def staff_register_staff(university):
    """Lets a logged-in staff member create another staff account."""
    print("Available departments:")
    for d in university.departments.values():
        print(f"   - {d.name}")
    dept_name = get_text_input("Assign new staff to department: ")
    department = university.departments.get(dept_name)
    if not department:
        print("No such department. Add it first.")
        return

    name = get_name_input("New Staff Name: ")
    staff_id = get_text_input("Choose a Staff ID for them: ")
    if university.find_staff(staff_id):
        print("A staff account with that ID already exists.")
        return
    password = get_password_input("Set a password for this staff account: ")

    new_staff = Staff(name, staff_id, password, department)
    university.add_staff(new_staff)
    print("Staff account created successfully.")


def staff_menu(university, staff):
    """Shows the logged-in staff member's menu and dispatches their
    numeric choice to the matching staff action, looping until they
    choose to log out."""
    menu = """
======================================================================
 STAFF MENU — logged in as: {name}
======================================================================
 1. Add department
 2. Add course
 3. Add student record
 4. Enter result for a student
 5. Update an existing result
 6. Search for a student
 7. View all students
 8. View departmental records
 9. Register a new staff account
 10. Run analytics report (CSV + charts)
 11. Log out
""".format(name=staff.name)

    print(menu)
    while True:
        choice = input("Choose: ")
        if choice == "1":
            staff_add_department(university)
        elif choice == "2":
            staff_add_course(university)
        elif choice == "3":
            staff_add_student(university)
        elif choice == "4":
            staff_enter_result(university, staff)
        elif choice == "5":
            staff_update_result(university)
        elif choice == "6":
            staff_search_student(university)
        elif choice == "7":
            university.display_all_students()
        elif choice == "8":
            university.display_department_records()
        elif choice == "9":
            staff_register_staff(university)
        elif choice == "10":
            run_full_analytics(university.all_results())
        elif choice == "11":
            print("Logging out...")
            break
        else:
            print("Invalid choice.")
        print(menu)


# ============================================================================
# STUDENT ACTIONS
# ============================================================================

def student_enroll(university, student):
    """Repeatedly runs the 'enroll in a course' flow until the student
    chooses not to enroll in another one."""
    while True:
        _student_enroll_once(university, student)
        if not ask_repeat("Enroll in another course?"):
            break


def _student_enroll_once(university, student):
    """Runs a single enrollment interaction: lists available courses,
    checks the student isn't already enrolled, and creates the
    Enrollment if the semester is still active."""
    print("Available courses:")
    for c in university.courses.values():
        print(f"   - {c.code}: {c.name} ({c.credit_units} units)")
    code = get_text_input("Course code to enroll in: ").upper()
    course = university.courses.get(code)
    if not course:
        print("No such course.")
        return

    for e in student.enrollments:
        if e.course.code == code:
            print("You are already enrolled in this course.")
            return

    try:
        enrollment = Enrollment(student, course, course.semester)
    except SemesterNotActiveError as e:
        print(f"Could not enroll: {e}")
        return

    student.add_enrollment(enrollment)
    print(f"Enrolled in {course.code} - {course.name}.")


def student_view_results(student):
    """Prints every result the student has, with attendance/exam/total/grade."""
    if not student.results:
        print("No results recorded yet.")
        return
    print("===== MY RESULTS =====")
    for result in student.results:
        print(f"{result.enrollment.course.code} | Attendance {result.enrollment.attendance_score} | "
              f"Exam {result.exam_score} | Total {result.total_score} | Grade {result.grade}")


def student_view_gpa(student):
    """Prints the student's current-semester GPA (via GPACalculator)
    and their overall CGPA."""
    calc = GPACalculator()
    print("GPA:", calc.calculate_gpa(student))
    print("CGPA:", student.cgpa)


def student_view_carryovers(student):
    """Refreshes and prints the student's list of carryover courses."""
    student.check_progression()  # refreshes student.carryovers
    if not student.carryovers:
        print("You have no carryover courses. ")
        return
    print("===== CARRYOVER COURSES =====")
    for course in student.carryovers:
        print(f"- {course.code} ({course.name})")


def student_view_profile(student):
    """Prints the student's personal/academic info and progression status."""
    print("===== MY PROFILE =====")
    print("Name:", student.name)
    print("Matric Number:", student.matric_no)
    print("Department:", student.department.name)
    print("Level:", student.level)
    print("Status:", student.check_progression())


def student_menu(university, student):
    """Shows the logged-in student's menu and dispatches their numeric
    choice to the matching student action, looping until they choose
    to log out."""
    menu = """
======================================================================
 STUDENT MENU — logged in as: {name}
======================================================================
 1. Enroll for a course
 2. View my results
 3. View my GPA / CGPA
 4. View my carryovers
 5. View my personal information
 6. Log out
""".format(name=student.name)

    print(menu)
    while True:
        choice = input("Choose: ")
        if choice == "1":
            student_enroll(university, student)
        elif choice == "2":
            student_view_results(student)
        elif choice == "3":
            student_view_gpa(student)
        elif choice == "4":
            student_view_carryovers(student)
        elif choice == "5":
            student_view_profile(student)
        elif choice == "6":
            print("Logging out...")
            break
        else:
            print("Invalid choice.")
        print(menu)


# ============================================================================
# LOGIN / ENTRY POINT
# ============================================================================

MAX_LOGIN_ATTEMPTS = 4


def login_as_staff(university):
    """Logs a staff member in: looks up their staff ID, then gives them
    up to MAX_LOGIN_ATTEMPTS tries to type the matching password before
    logging them out."""
    staff_id = get_text_input("Staff ID: ")
    staff = university.find_staff(staff_id)
    if not staff:
        print("Invalid staff ID or password.")
        return None

    attempts = 0
    while attempts < MAX_LOGIN_ATTEMPTS:
        password = masked_input("Password: ")
        if password == staff.password:
            print(f"Welcome, {staff.name}.")
            return staff
        attempts += 1
        remaining = MAX_LOGIN_ATTEMPTS - attempts
        if remaining > 0:
            print(f"Incorrect password. {remaining} attempt(s) remaining.")
        else:
            print("Too many failed attempts. You have been logged out.")
    return None


def login_as_student(university):
    """Logs a student in: looks up their matric number, then gives them
    up to MAX_LOGIN_ATTEMPTS tries to type the matching password before
    logging them out."""
    matric = get_text_input("Matric Number: ")
    student = university.find_student(matric)
    if not student:
        print("Invalid matric number or password.")
        return None

    attempts = 0
    while attempts < MAX_LOGIN_ATTEMPTS:
        password = masked_input("Password: ")
        if password == student.password:
            print(f"Welcome, {student.name}.")
            return student
        attempts += 1
        remaining = MAX_LOGIN_ATTEMPTS - attempts
        if remaining > 0:
            print(f"Incorrect password. {remaining} attempt(s) remaining.")
        else:
            print("Too many failed attempts. You have been logged out.")
    return None


def first_time_setup(university):
    """
    Bootstraps the system with at least one department and one staff
    account, so there is always a way to log in on a fresh run.
    """
    print("No staff accounts exist yet. Let's create the first one.")
    dept_name = get_name_input("Department Name: ")
    dept_head = get_name_input("Department Head: ")
    department = Department(dept_name, dept_head)
    university.add_department(department)

    name = get_name_input("Staff Name: ")
    staff_id = get_text_input("Choose a Staff ID: ")
    password = get_password_input("Choose a password: ")
    staff = Staff(name, staff_id, password, department)
    university.add_staff(staff)
    print("Staff account created. You can now log in.")


def main():
    """Program entry point: bootstraps the first staff account if none
    exist yet, then shows the top-level login menu and routes the
    user's choice to the staff or student login flow until they exit."""
    university = University("University Records System")

    menu = """
======================================================================
 UNIVERSITY ACADEMIC RECORDS SYSTEM
======================================================================
 1. Log in as Staff
 2. Log in as Student
 3. Exit
"""
    print(menu)
    while True:
        if not university.staff:
            first_time_setup(university)
            print(menu)

        choice = input("Choose: ")

        if choice == "1":
            staff = login_as_staff(university)
            if staff:
                staff_menu(university, staff)
        elif choice == "2":
            student = login_as_student(university)
            if student:
                student_menu(university, student)
        elif choice == "3":
            print("Goodbye.")
            break
        else:
            print("Invalid choice.")
        print(menu)

if __name__ == "__main__":
    main()