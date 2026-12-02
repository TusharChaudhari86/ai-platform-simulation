import type { AccessUser, Column } from "@/types";

interface Props {
  columns: Column[];
  users: AccessUser[];
  selected: string;
  onPick: (email: string) => void;
}

function Status({ user, columns }: { user: AccessUser; columns: Column[] }) {
  const holds = (signIn: boolean) => columns.some((c) => c.sign_in === signIn && user.keys.includes(c.key));
  if (!holds(true)) return <span className="badge b-warn" title="Not in a sign-in group: cannot reach the SSO frontend">No sign-in</span>;
  if (!holds(false)) return <span className="badge b-off">Sign-in only</span>;
  return <span className="badge b-ok">Active</span>;
}

/** Who is in which access group. Click a row to pick that user. */
export function UsersTable({ columns, users, selected, onPick }: Props) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>User</th>
            {columns.map((column) => (
              <th key={column.key} className="c" title={column.display_name}>
                {column.key}
                <span className="grants">{column.grants}</span>
              </th>
            ))}
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {users.length === 0 && (
            <tr className="no-hover">
              <td className="empty" colSpan={columns.length + 2}>No one has access yet</td>
            </tr>
          )}
          {users.map((user) => (
            <tr key={user.id} className={user.email === selected ? "selected" : ""} onClick={() => onPick(user.email)}>
              <td className="who">
                <b>{user.name}</b>
                <span className="mono faint">{user.email}</span>
              </td>
              {columns.map((column) => (
                <td key={column.key} className="c">
                  {user.keys.includes(column.key) ? <span className="yes">✓</span> : <span className="no">–</span>}
                </td>
              ))}
              <td><Status user={user} columns={columns} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
