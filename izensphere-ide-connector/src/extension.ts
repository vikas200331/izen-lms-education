import * as vscode from 'vscode';
import { IzensphereClient } from './api';
import { IzensphereTreeProvider } from './sidebar';

export function activate(context: vscode.ExtensionContext) {
  const coursesProvider = new IzensphereTreeProvider();
  const tasksProvider = new IzensphereTreeProvider();

  vscode.window.registerTreeDataProvider('izensphereCourses', coursesProvider);
  vscode.window.registerTreeDataProvider('izensphereTasks', tasksProvider);

  const redeemCmd = vscode.commands.registerCommand('izensphere.redeemTicket', async () => {
    const baseUrl = await vscode.window.showInputBox({
      prompt: 'Enter Izensphere LMS URL',
      value: 'https://izensphere.lms.com',
    });
    if (!baseUrl) return;

    const ticket = await vscode.window.showInputBox({
      prompt: 'Paste your single-use Launch Ticket from Izensphere LMS',
      password: true,
    });
    if (!ticket) return;

    const client = new IzensphereClient(baseUrl);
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
    } catch (err: any) {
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
    async handleUri(uri: vscode.Uri) {
      const params = new URLSearchParams(uri.query);
      const ticket = params.get('ticket');
      const baseUrl = params.get('url') || 'https://izensphere.lms.com';
      if (!ticket) return;
      const client = new IzensphereClient(baseUrl);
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
      } catch (err: any) {
        vscode.window.showErrorMessage(`Connection failed: ${err.message || err}`);
      }
    },
  });

  context.subscriptions.push(redeemCmd, syncCmd, submitCmd, uriHandler);
}

export function deactivate() {}
