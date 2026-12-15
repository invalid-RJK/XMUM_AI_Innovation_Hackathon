import type { SurveyPart } from "../../types/domain";

/** The two parts of every survey, in order. */
export const SURVEY_PARTS: { part: SurveyPart; title: string; text: string }[] = [
  {
    part: "timetable",
    title: "Timetable and assessments",
    text: "Your weekly workload, the class timetable, and managing time around quizzes, assignments and exams.",
  },
  {
    part: "difficulty",
    title: "Difficulty of the course",
    text: "How hard the course itself is, topic by topic, apart from how much work it takes.",
  },
];
