import * as https from 'https';
import * as http from 'http';

export interface LaunchSession {
  session_id: string;
  session_token: string;
  user: string;
  course: string;
  batch?: string;
  environment: string;
  workspace: string;
  expires_at: string;
}

export class IzensphereClient {
  constructor(private baseUrl: string, private sessionToken?: string) {}

  public setSessionToken(token: string) {
    this.sessionToken = token;
  }

  public async redeemTicket(ticket: string): Promise<LaunchSession> {
    return this.post('/api/method/lms.ide_integration.api.launch.redeem_ticket', { ticket });
  }

  public async getWorkspace(workspaceName: string): Promise<any> {
    return this.post('/api/method/lms.ide_integration.api.workspace.get_workspace', {
      workspace_name: workspaceName,
    });
  }

  private post(path: string, body: Record<string, unknown>): Promise<any> {
    return new Promise((resolve, reject) => {
      const url = new URL(path, this.baseUrl);
      const payload = JSON.stringify(body);
      const lib = url.protocol === 'https:' ? https : http;
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(payload).toString(),
      };
      if (this.sessionToken) {
        headers['X-Izensphere-Session'] = this.sessionToken;
      }

      const req = lib.request(
        url,
        { method: 'POST', headers },
        (res) => {
          let data = '';
          res.on('data', (chunk) => (data += chunk));
          res.on('end', () => {
            try {
              const parsed = JSON.parse(data);
              if (res.statusCode && res.statusCode >= 400) {
                reject(new Error(parsed.exception || parsed.message || `HTTP ${res.statusCode}`));
              } else {
                resolve(parsed.message ?? parsed);
              }
            } catch (err) {
              reject(err);
            }
          });
        }
      );
      req.on('error', reject);
      req.write(payload);
      req.end();
    });
  }
}
