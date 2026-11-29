import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1",
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("sim_access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export type Role = "coordinator" | "teacher" | "student";
export type User = { id: string; full_name: string; email: string; roles: Role[] };
export type Classroom = { id: string; school_id: string; name: string; grade_label?: string | null; school_timezone: string };
export type School = { id: string; name: string; timezone: string; is_active: boolean };
export type Assignment = {
  id: string; classroom_id: string; title: string; instructions: string;
  status: string; due_at: string | null; timezone: string;
  recipient_id?: string | null; my_status?: string | null; my_blocked_reason?: string | null;
};
export type AssignmentHistoryFeedback = { feedback_id: string; author_id: string; author_name: string; feedback_text: string; created_at: string };
export type AssignmentHistoryAttempt = { submission_id: string; submitted_at: string; text_content: string | null; file_name: string | null; mime_type: string | null; file_size_bytes: number | null; feedback: AssignmentHistoryFeedback[] };
export type AssignmentHistory = { assignment_id: string; assignment_title: string; assignment_instructions: string; assignment_status: string; due_at: string | null; timezone: string; recipient_id: string; recipient_status: string; blocked_reason: string | null; attempts: AssignmentHistoryAttempt[] };
export type TeacherAssignmentProgress = { assignment_id: string; assignment_status: string; total_recipients: number; status_counts: Record<string, number>; recipients: { recipient_id: string; student_id: string; student_name: string; status: string; blocked_reason: string | null; acknowledged_at: string | null; submitted_at: string | null; completed_at: string | null }[] };
export type TeacherSubmission = { submission_id: string; assignment_id: string; assignment_title: string; assignment_instructions: string; due_at: string | null; recipient_id: string; student_id: string; student_name: string; recipient_status: string; submitted_at: string | null; submission_created_at: string; attempt_number: number; total_attempts: number; is_latest_attempt: boolean; text_content: string | null; file_name: string | null; mime_type: string | null; file_size_bytes: number | null };
export type ClassroomStudent = { user_id: string; full_name: string; email: string; membership_status: string; telegram_linked: boolean; telegram_username?: string | null };
export type Notification = { id: string; title: string; message: string; read_at?: string | null; created_at: string };

export const authApi = {
  async login(email: string, password: string) {
    const { data } = await api.post<{ access_token: string }>("/auth/login", { email, password });
    localStorage.setItem("sim_access_token", data.access_token);
    return data;
  },
  async register(full_name: string, email: string, password: string) {
    const { data } = await api.post<{ access_token: string; user: User }>("/auth/register", { full_name, email, password });
    localStorage.setItem("sim_access_token", data.access_token);
    return data;
  },
  async me() { return (await api.get<User>("/auth/me")).data; },
  logout() { localStorage.removeItem("sim_access_token"); },
};

export const schoolApi = {
  async list() { return (await api.get<School[]>("/schools/me")).data; },
  async create(payload: { name: string; timezone: string }) { return (await api.post<School>("/schools", payload)).data; },
};

export const classroomApi = {
  async list() { return (await api.get<Classroom[]>("/classrooms")).data; },
  async create(payload: { school_id: string; name: string; grade_label?: string | null }) { return (await api.post<Classroom>("/classrooms", payload)).data; },
  async addTeacher(classroomId: string, userId: string) { return (await api.post(`/classrooms/${classroomId}/teachers`, { user_id: userId })).data; },
  async addTeacherByEmail(classroomId: string, email: string) { return (await api.post(`/classrooms/${classroomId}/teachers/by-email`, { email })).data; },
  async addStudent(classroomId: string, userId: string) { return (await api.post(`/classrooms/${classroomId}/students`, { user_id: userId })).data; },
  async addStudentByEmail(classroomId: string, email: string) { return (await api.post(`/classrooms/${classroomId}/students/by-email`, { email })).data; },
  async listStudents(classroomId: string) { return (await api.get<ClassroomStudent[]>(`/classrooms/${classroomId}/students`)).data; },
  async listSubmissions(classroomId: string) { return (await api.get<TeacherSubmission[]>(`/classrooms/${classroomId}/submissions`)).data; },
};

export const assignmentApi = {
  async list(classroomId?: string) {
    return (await api.get<Assignment[]>("/assignments", { params: classroomId ? { classroom_id: classroomId } : {} })).data;
  },
  async create(payload: {
    classroom_id: string; title: string; instructions: string; target_type: "class";
    timezone: string; due_at: string | null;
  }) { return (await api.post("/assignments", payload)).data; },
  async progress(assignmentId: string) {
    return (await api.get<TeacherAssignmentProgress>(`/assignments/${assignmentId}/progress`)).data;
  },
  async updateProgress(recipientId: string, status: "acknowledged" | "in_progress" | "blocked") {
    return (await api.patch(`/assignments/recipients/${recipientId}/progress`, { status })).data;
  },
  async history(recipientId: string) {
    return (await api.get<AssignmentHistory>(`/submissions/recipients/${recipientId}/history`)).data;
  },
  async submit(recipientId: string, textContent: string, file?: File | null) {
    const form = new FormData();
    if (textContent.trim()) form.append("text_content", textContent.trim());
    if (file) form.append("file", file);
    return (await api.post(`/assignments/recipients/${recipientId}/submissions`, form, {
      headers: { "Content-Type": "multipart/form-data" },
    })).data;
  },
};

export const reviewApi = {
  async review(submissionId: string, feedbackText: string, decision: "completed" | "needs_revision") {
    return (await api.post(`/reviews/submissions/${submissionId}`, { feedback_text: feedbackText, decision })).data;
  },
};

export type TelegramLinkResponse = { telegram_link: string; expires_at: string; message: string };

export const telegramApi = {
  async createLink() {
    return (await api.post<TelegramLinkResponse>("/telegram/link-token")).data;
  },
};

export const notificationApi = {
  async list() { return (await api.get<{ items: Notification[]; unread_count: number }>("/notifications")).data; },
};

export default api;
