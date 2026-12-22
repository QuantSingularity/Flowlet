// ============================================================================
// authService - integrates with Flowlet Flask backend
// ============================================================================
import { apiClient, TokenManager } from "./client";
import type { LoginCredentials, RegisterData, User } from "@/types";
import { selection } from "@/console/api";

/** A published development login, listed by the backend only when demo accounts are enabled. */
export interface DemoAccount {
  key: string;
  label: string;
  email: string;
  password: string;
  description: string;
}


interface AuthResponse {
  user: User;
  access_token: string;
  refresh_token?: string;
}

function mapBackendUser(data: Record<string, unknown>): User {
  return {
    id: String(data.id ?? data.user_id ?? ""),
    email: String(data.email ?? ""),
    firstName: String(data.first_name ?? data.firstName ?? ""),
    lastName: String(data.last_name ?? data.lastName ?? ""),
    fullName: String(
      data.full_name ??
        data.fullName ??
        `${data.first_name ?? ""} ${data.last_name ?? ""}`.trim(),
    ),
    role: (data.role as User["role"]) ?? "customer",
    permissions: (data.permissions as User["permissions"]) ?? [],
    isEmailVerified: Boolean(
      data.is_email_verified ?? data.isEmailVerified ?? false,
    ),
    isPhoneVerified: Boolean(
      data.is_phone_verified ?? data.isPhoneVerified ?? false,
    ),
    kycStatus: (data.kyc_status ??
      data.kycStatus ??
      "not_started") as User["kycStatus"],
    mfaEnabled: Boolean(data.mfa_enabled ?? data.mfaEnabled ?? false),
    status: (data.status as User["status"]) ?? "active",
    phoneNumber: data.phone_number as string | undefined,
    createdAt: String(
      data.created_at ?? data.createdAt ?? new Date().toISOString(),
    ),
    updatedAt: String(
      data.updated_at ?? data.updatedAt ?? new Date().toISOString(),
    ),
  };
}

class AuthService {
  async login(credentials: LoginCredentials): Promise<AuthResponse> {
    try {
      const data = await apiClient.post<Record<string, unknown>>(
        "/auth/login",
        credentials,
        { skipAuth: true },
      );
      const access = String(data.access_token ?? data.token ?? "");
      const refresh = data.refresh_token
        ? String(data.refresh_token)
        : undefined;
      TokenManager.setTokens(access, refresh);
      // A workspace remembered from another user would not belong to this one.
      selection.setOrg(null);
      // The login endpoint returns only tokens, not the user. Fetch the
      // authenticated user separately now that the token is set.
      let user: User;
      if (data.user) {
        user = mapBackendUser(data.user as Record<string, unknown>);
      } else {
        const status =
          await apiClient.get<Record<string, unknown>>("/auth/status");
        user = mapBackendUser(
          (status.user as Record<string, unknown>) ?? status,
        );
      }
      this._storeUser(user);
      return { user, access_token: access, refresh_token: refresh };
    } catch (err) {
      throw err;
    }
  }

  async register(userData: RegisterData): Promise<AuthResponse> {
    const payload = {
      email: userData.email,
      password: userData.password,
      first_name: userData.firstName,
      last_name: userData.lastName,
      phone_number: userData.phoneNumber,
    };
    // The register endpoint creates the account but does not return tokens
    // (it returns a verification token). Log in immediately afterwards to
    // obtain the access/refresh tokens and the authenticated user.
    await apiClient.post<Record<string, unknown>>("/auth/register", payload, {
      skipAuth: true,
    });
    return this.login({
      email: userData.email,
      password: userData.password,
    });
  }

  async logout(): Promise<void> {
    try {
      await apiClient.post("/auth/logout");
    } catch {
      /* ignore server errors on logout */
    } finally {
      TokenManager.clearTokens();
      this._clearUser();
      selection.setOrg(null);
    }
  }

  /** Demo logins offered on the sign-in page; empty when the backend has none (always in production). */
  async getDemoAccounts(): Promise<DemoAccount[]> {
    try {
      const data = await apiClient.get<{ accounts?: DemoAccount[] }>("/auth/demo-accounts", { skipAuth: true });
      return Array.isArray(data.accounts) ? data.accounts : [];
    } catch {
      return [];
    }
  }

  async getCurrentUser(): Promise<User> {
    const stored = this.getCurrentUserFromStorage();
    if (stored) return stored;

    const data = await apiClient.get<Record<string, unknown>>("/auth/status");
    const user = mapBackendUser((data.user as Record<string, unknown>) ?? data);
    this._storeUser(user);
    return user;
  }

  async refreshToken(): Promise<string> {
    const refresh = TokenManager.getRefreshToken();
    if (!refresh) throw new Error("No refresh token");

    const data = await apiClient.post<Record<string, unknown>>(
      "/auth/refresh",
      { refresh_token: refresh },
      { skipAuth: true },
    );
    const newAccess = String(data.access_token ?? data.token ?? "");
    TokenManager.setTokens(newAccess);
    return newAccess;
  }

  async requestPasswordReset(email: string): Promise<void> {
    await apiClient.post(
      "/auth/password/reset/request",
      { email },
      { skipAuth: true },
    );
  }

  async confirmPasswordReset(
    token: string,
    newPassword: string,
  ): Promise<void> {
    await apiClient.post(
      "/auth/password/reset/confirm",
      { token, new_password: newPassword },
      { skipAuth: true },
    );
  }

  isAuthenticated(): boolean {
    const token = TokenManager.getAccessToken();
    if (!token) return false;
    return !TokenManager.isTokenExpired(token);
  }

  getCurrentUserFromStorage(): User | null {
    try {
      const raw = sessionStorage.getItem("flowlet_user");
      if (!raw) return null;
      return JSON.parse(raw) as User;
    } catch {
      return null;
    }
  }

  private _storeUser(user: User): void {
    try {
      sessionStorage.setItem("flowlet_user", JSON.stringify(user));
    } catch {
      /* ignore */
    }
  }

  private _clearUser(): void {
    try {
      sessionStorage.removeItem("flowlet_user");
    } catch {
      /* ignore */
    }
  }
}

export const authService = new AuthService();
