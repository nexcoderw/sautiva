import type { ReactNode } from "react";

import styles from "./page-header.module.css";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <header className={styles.header}>
      <div className={styles.text}>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions ? <div className={styles.actions}>{actions}</div> : null}
    </header>
  );
}

export function PageToolbar({
  summary,
  tools,
}: {
  summary: ReactNode;
  tools?: ReactNode;
}) {
  return (
    <div className={styles.toolbar}>
      <div className={styles.summary}>{summary}</div>
      {tools && <div className={styles.tools}>{tools}</div>}
    </div>
  );
}
