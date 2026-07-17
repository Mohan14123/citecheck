import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Legislative AI',
  description: 'Enterprise RAG Chat Interface for Legal Documents',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" data-theme="dark">
      <body>{children}</body>
    </html>
  );
}
