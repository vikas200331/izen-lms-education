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
exports.activate = activate;
exports.deactivate = deactivate;
const vscode = __importStar(require("vscode"));
const api_1 = require("./api");
const sidebar_1 = require("./sidebar");
function activate(context) {
    const coursesProvider = new sidebar_1.IzensphereTreeProvider();
    const tasksProvider = new sidebar_1.IzensphereTreeProvider();
    vscode.window.registerTreeDataProvider('izensphereCourses', coursesProvider);
    vscode.window.registerTreeDataProvider('izensphereTasks', tasksProvider);
    const redeemCmd = vscode.commands.registerCommand('izensphere.redeemTicket', async () => {
        const baseUrl = await vscode.window.showInputBox({
            prompt: 'Enter Izensphere LMS URL',
            value: 'https://izensphere.lms.com',
        });
        if (!baseUrl)
            return;
        const ticket = await vscode.window.showInputBox({
            prompt: 'Paste your single-use Launch Ticket from Izensphere LMS',
            password: true,
        });
        if (!ticket)
            return;
        const client = new api_1.IzensphereClient(baseUrl);
        try {
            const session = await client.redeemTicket(ticket);
            await context.secrets.store('izensphere.sessionToken', session.session_token);
            coursesProvider.setItems([
                `Course: ${session.course}`,
                `Batch: ${session.batch || 'Course-Only'}`,
                `Workspace: ${session.workspace}`,
            ]);
            tasksProvider.setItems(['Sync Status: Connected', `User: ${session.user}`]);
            vscode.window.showInformationMessage(`Connected to Izensphere LMS (${session.course}).`);
        }
        catch (err) {
            vscode.window.showErrorMessage(`Connection failed: ${err.message || err}`);
        }
    });
    const syncCmd = vscode.commands.registerCommand('izensphere.syncWorkspace', () => {
        vscode.window.showInformationMessage('Izensphere Workspace synchronization triggered.');
    });
    const submitCmd = vscode.commands.registerCommand('izensphere.submitAssignment', () => {
        vscode.window.showInformationMessage('Izensphere Assignment submission triggered.');
    });
    const uriHandler = vscode.window.registerUriHandler({
        async handleUri(uri) {
            const params = new URLSearchParams(uri.query);
            const ticket = params.get('ticket');
            const baseUrl = params.get('url') || 'https://izensphere.lms.com';
            if (!ticket)
                return;
            const client = new api_1.IzensphereClient(baseUrl);
            try {
                const session = await client.redeemTicket(ticket);
                await context.secrets.store('izensphere.sessionToken', session.session_token);
                coursesProvider.setItems([
                    `Course: ${session.course}`,
                    `Batch: ${session.batch || 'Course-Only'}`,
                    `Workspace: ${session.workspace}`,
                ]);
                tasksProvider.setItems(['Sync Status: Connected', `User: ${session.user}`]);
                vscode.window.showInformationMessage(`Connected to Izensphere LMS (${session.course}).`);
            }
            catch (err) {
                vscode.window.showErrorMessage(`Connection failed: ${err.message || err}`);
            }
        },
    });
    context.subscriptions.push(redeemCmd, syncCmd, submitCmd, uriHandler);
}
function deactivate() { }
//# sourceMappingURL=extension.js.map