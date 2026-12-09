import * as vscode from 'vscode';

export class IzensphereTreeProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
  private _onDidChangeTreeData = new vscode.EventEmitter<vscode.TreeItem | undefined>();
  readonly onDidChangeTreeData = this._onDidChangeTreeData.event;
  private items: string[] = ['Not connected. Run "Izensphere: Connect with Launch Ticket".'];

  public setItems(newItems: string[]) {
    this.items = newItems;
    this._onDidChangeTreeData.fire(undefined);
  }

  getTreeItem(element: vscode.TreeItem): vscode.TreeItem {
    return element;
  }

  getChildren(): Thenable<vscode.TreeItem[]> {
    return Promise.resolve(
      this.items.map((label) => new vscode.TreeItem(label, vscode.TreeItemCollapsibleState.None))
    );
  }
}
