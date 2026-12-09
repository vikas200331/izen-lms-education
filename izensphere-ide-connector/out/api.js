"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.IzensphereClient = void 0;
const https = __importStar(require("https"));
const http = __importStar(require("http"));
class IzensphereClient {
    baseUrl;
    sessionToken;
    constructor(baseUrl, sessionToken) {
        this.baseUrl = baseUrl;
        this.sessionToken = sessionToken;
    }
    setSessionToken(token) {
        this.sessionToken = token;
    }
    async redeemTicket(ticket) {
        return this.post('/api/method/lms.ide_integration.api.launch.redeem_ticket', { ticket });
    }
    async getWorkspace(workspaceName) {
        return this.post('/api/method/lms.ide_integration.api.workspace.get_workspace', {
            workspace_name: workspaceName,
        });
    }
    post(path, body) {
        return new Promise((resolve, reject) => {
            const url = new URL(path, this.baseUrl);
            const payload = JSON.stringify(body);
            const lib = url.protocol === 'https:' ? https : http;
            const headers = {
                'Content-Type': 'application/json',
                'Content-Length': Buffer.byteLength(payload).toString(),
            };
            if (this.sessionToken) {
                headers['X-Izensphere-Session'] = this.sessionToken;
            }
            const req = lib.request(url, { method: 'POST', headers }, (res) => {
                let data = '';
                res.on('data', (chunk) => (data += chunk));
                res.on('end', () => {
                    try {
                        const parsed = JSON.parse(data);
                        if (res.statusCode && res.statusCode >= 400) {
                            reject(new Error(parsed.exception || parsed.message || `HTTP ${res.statusCode}`));
                        }
                        else {
                            resolve(parsed.message ?? parsed);
                        }
                    }
                    catch (err) {
                        reject(err);
                    }
                });
            });
            req.on('error', reject);
            req.write(payload);
            req.end();
        });
    }
}
exports.IzensphereClient = IzensphereClient;
//# sourceMappingURL=api.js.map