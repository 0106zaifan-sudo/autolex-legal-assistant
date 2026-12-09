import { createRoot } from "react-dom/client";
import "./style.css";
import "./design-glass.css";
import "./design-review.css";
import "./design-clarity.css";
import "./workspace.css";
import "./chat.css";
import { Chat } from "./Chat";
createRoot(document.getElementById("root")!).render(<Chat />);
