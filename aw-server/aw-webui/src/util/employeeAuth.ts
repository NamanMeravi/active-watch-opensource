// Admin sign-in for the central workforce server.
import { getClient, setEmployeeSessionToken } from '~/util/awclient';

export interface AdminUser {
  id: string;
  username: string;
  name: string;
  role: 'admin' | 'registrar';
}

export interface EmployeeAuthStatus {
  configured: boolean;
  authenticated: boolean;
  user: AdminUser | null;
}

interface AuthResponse {
  token: string;
  user: AdminUser;
}

let currentUser: AdminUser | null = null;

export function getCurrentAdmin(): AdminUser | null {
  return currentUser;
}

export async function getEmployeeAuthStatus(): Promise<EmployeeAuthStatus> {
  const response = await getClient().req.get<EmployeeAuthStatus>('/0/auth/status');
  currentUser = response.data.user;
  return response.data;
}

export async function setupEmployeeAccount(
  name: string,
  username: string,
  password: string
): Promise<void> {
  const response = await getClient().req.post<AuthResponse>('/0/auth/setup', {
    name,
    username,
    password,
  });
  currentUser = response.data.user;
  setEmployeeSessionToken(response.data.token);
}

export async function signInEmployee(username: string, password: string): Promise<void> {
  const response = await getClient().req.post<AuthResponse>('/0/auth/login', {
    username,
    password,
  });
  currentUser = response.data.user;
  setEmployeeSessionToken(response.data.token);
}

export async function signOutEmployee(): Promise<void> {
  try {
    await getClient().req.post('/0/auth/logout');
  } finally {
    currentUser = null;
    setEmployeeSessionToken(null);
  }
}
