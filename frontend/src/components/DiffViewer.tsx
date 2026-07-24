"use client";

import React, { useMemo } from 'react';
import { diffWords } from 'diff';

interface DiffViewerProps {
  oldText: string;
  newText: string;
}

export default function DiffViewer({ oldText, newText }: DiffViewerProps) {
  const differences = useMemo(() => diffWords(oldText, newText), [oldText, newText]);

  return (
    <div className="diff-viewer">
      {differences.map((part, index) => {
        let className = 'diff-part';
        if (part.added) {
          className += ' diff-added';
        } else if (part.removed) {
          className += ' diff-removed';
        }

        return (
          <span key={index} className={className}>
            {part.value}
          </span>
        );
      })}
    </div>
  );
}
