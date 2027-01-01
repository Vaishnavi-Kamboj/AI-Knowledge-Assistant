import { BrowserRouter, Routes, Route } from "react-router-dom";
import StitchPage from "./StitchPage";

export default function App() {
  return <BrowserRouter><Routes>
    <Route path="/" element={<StitchPage page="dashboard" />} />
    <Route path="/chat" element={<StitchPage page="chat" />} />
    <Route path="/documents" element={<StitchPage page="documents" />} />
    <Route path="/history" element={<StitchPage page="history" />} />
    <Route path="/settings" element={<StitchPage page="settings" />} />
    <Route path="*" element={<StitchPage page="dashboard" />} />
  </Routes></BrowserRouter>;
}
