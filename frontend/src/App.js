import React, { useState, useEffect } from "react";
import "./App.css";
import axios from "axios";

// Import UI components
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./components/ui/card";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { Textarea } from "./components/ui/textarea";
import { Badge } from "./components/ui/badge";
import { Progress } from "./components/ui/progress";
import { Separator } from "./components/ui/separator";
import { ScrollArea } from "./components/ui/scroll-area";
import { Alert, AlertDescription } from "./components/ui/alert";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./components/ui/tabs";

// Icons
import { Upload, FileText, MessageCircle, BookOpen, Search, Trash2, AlertCircle, CheckCircle } from "lucide-react";

import Flashcard from "./components/Flashcard";
import MicroChallenge from "./components/MicroChallenge";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

function App() {
  const [documents, setDocuments] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState("upload");

  const userId = "demo-user"; // Replace with real user auth if available

  // Fetch documents on component mount
  useEffect(() => {
    fetchDocuments();
  }, []);

  const fetchDocuments = async () => {
    try {
      console.log("Fetching documents from:", `${API}/documents`);
      const response = await axios.get(`${API}/documents`);
      console.log("Documents fetched:", response.data);
      setDocuments(response.data);
    } catch (error) {
      console.error("Error fetching documents:", error);
      setError("Failed to fetch documents");
    }
  };

  const handleFileSelect = (event) => {
    const file = event.target.files[0];
    if (file && file.type === "application/pdf") {
      setSelectedFile(file);
      setError("");
      console.log("File selected:", file.name, file.size);
    } else {
      setError("Please select a PDF file");
      setSelectedFile(null);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setError("Please select a file first");
      return;
    }

    setUploading(true);
    setError("");
    console.log("Starting upload for:", selectedFile.name);

    const formData = new FormData();
    formData.append("file", selectedFile);

    try {
      console.log("Uploading to:", `${API}/documents/upload`);
      const response = await axios.post(`${API}/documents/upload`, formData, {
        headers: {
          "Content-Type": "multipart/form-data",
        },
      });

      console.log("Upload successful:", response.data);
      setSelectedFile(null);
      setActiveTab("documents");
      await fetchDocuments();
      
      // Reset file input
      const fileInput = document.getElementById("file-input");
      if (fileInput) fileInput.value = "";
      
    } catch (error) {
      console.error("Upload error:", error);
      console.error("Error response:", error.response?.data);
      setError(error.response?.data?.detail || "Failed to upload document");
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDocument = async (documentId) => {
    try {
      await axios.delete(`${API}/documents/${documentId}`);
      await fetchDocuments();
    } catch (error) {
      console.error("Delete error:", error);
      setError("Failed to delete document");
    }
  };

  const handleAskQuestion = async () => {
    if (!question.trim()) {
      setError("Please enter a question");
      return;
    }

    if (documents.length === 0) {
      setError("Please upload at least one document first");
      return;
    }

    setLoading(true);
    setError("");
    setAnswer(null);

    try {
      const response = await axios.post(`${API}/question`, {
        question: question.trim(),
      });

      setAnswer(response.data);
      setActiveTab("chat");
    } catch (error) {
      console.error("Question error:", error);
      setError(error.response?.data?.detail || "Failed to process question");
    } finally {
      setLoading(false);
    }
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) return "0 Bytes";
    const k = 1024;
    const sizes = ["Bytes", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50 via-indigo-50 to-purple-50">
      {/* Header */}
      <div className="bg-white/80 backdrop-blur-sm border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-4 py-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-gradient-to-r from-blue-500 to-indigo-600 rounded-lg">
              <BookOpen className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="text-2xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent">
                StudyMate
              </h1>
              <p className="text-sm text-gray-600">AI-powered academic assistant</p>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="max-w-6xl mx-auto px-4 py-8">
        <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
          <TabsList className="grid w-full grid-cols-3 mb-8">
            <TabsTrigger value="upload" className="flex items-center gap-2">
              <Upload className="w-4 h-4" />
              Upload Documents
            </TabsTrigger>
            <TabsTrigger value="documents" className="flex items-center gap-2">
              <FileText className="w-4 h-4" />
              My Documents ({documents.length})
            </TabsTrigger>
            <TabsTrigger value="chat" className="flex items-center gap-2">
              <MessageCircle className="w-4 h-4" />
              Ask Questions
            </TabsTrigger>
          </TabsList>

          {/* Upload Tab */}
          <TabsContent value="upload" className="space-y-6">
            <Card className="bg-white/70 backdrop-blur-sm">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Upload className="w-5 h-5" />
                  Upload PDF Documents
                </CardTitle>
                <CardDescription>
                  Upload your PDF documents to start analyzing and asking questions
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="border-2 border-dashed border-gray-300 rounded-lg p-8 text-center hover:border-blue-400 transition-colors">
                  <div className="space-y-4">
                    <div className="flex justify-center">
                      <div className="p-4 bg-blue-100 rounded-full">
                        <FileText className="w-8 h-8 text-blue-600" />
                      </div>
                    </div>
                    <div>
                      <p className="text-lg font-medium text-gray-700">
                        {selectedFile ? selectedFile.name : "Choose a PDF file"}
                      </p>
                      {selectedFile && (
                        <p className="text-sm text-gray-500 mt-1">
                          {formatFileSize(selectedFile.size)}
                        </p>
                      )}
                    </div>
                    <Input
                      id="file-input"
                      type="file"
                      accept=".pdf"
                      onChange={handleFileSelect}
                      className="max-w-xs mx-auto"
                    />
                  </div>
                </div>

                <Button
                  onClick={handleUpload}
                  disabled={!selectedFile || uploading}
                  className="w-full bg-gradient-to-r from-blue-500 to-indigo-600 hover:from-blue-600 hover:to-indigo-700"
                >
                  {uploading ? (
                    <>
                      <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                      Processing...
                    </>
                  ) : (
                    <>
                      <Upload className="w-4 h-4 mr-2" />
                      Upload Document
                    </>
                  )}
                </Button>
              </CardContent>
            </Card>
          </TabsContent>

          {/* Documents Tab */}
          <TabsContent value="documents" className="space-y-6">
            <Card className="bg-white/70 backdrop-blur-sm">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FileText className="w-5 h-5" />
                  Your Documents
                </CardTitle>
                <CardDescription>
                  Manage your uploaded PDF documents
                </CardDescription>
              </CardHeader>
              <CardContent>
                {documents.length === 0 ? (
                  <div className="text-center py-8">
                    <div className="flex justify-center mb-4">
                      <div className="p-4 bg-gray-100 rounded-full">
                        <FileText className="w-8 h-8 text-gray-400" />
                      </div>
                    </div>
                    <p className="text-gray-500">No documents uploaded yet</p>
                    <Button
                      onClick={() => setActiveTab("upload")}
                      variant="outline"
                      className="mt-4"
                    >
                      Upload your first document
                    </Button>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {documents.map((doc) => (
                      <div
                        key={doc.id}
                        className="flex items-center justify-between p-4 border rounded-lg bg-white/50"
                      >
                        <div className="flex items-center gap-3">
                          <div className="p-2 bg-blue-100 rounded">
                            <FileText className="w-5 h-5 text-blue-600" />
                          </div>
                          <div>
                            <h3 className="font-medium text-gray-900">
                              {doc.filename}
                            </h3>
                            <div className="flex items-center gap-4 text-sm text-gray-500">
                              <span>{doc.page_count} pages</span>
                              <span>{formatFileSize(doc.file_size)}</span>
                              <span>
                                {new Date(doc.upload_date).toLocaleDateString()}
                              </span>
                            </div>
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge
                            variant={doc.status === "processed" ? "success" : "secondary"}
                            className="flex items-center gap-1"
                          >
                            {doc.status === "processed" ? (
                              <CheckCircle className="w-3 h-3" />
                            ) : (
                              <AlertCircle className="w-3 h-3" />
                            )}
                            {doc.status}
                          </Badge>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleDeleteDocument(doc.id)}
                            className="text-red-600 hover:text-red-700 hover:bg-red-50"
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          {/* Chat Tab */}
          <TabsContent value="chat" className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Question Input */}
              <Card className="bg-white/70 backdrop-blur-sm">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Search className="w-5 h-5" />
                    Ask a Question
                  </CardTitle>
                  <CardDescription>
                    Ask questions about your uploaded documents
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Textarea
                    placeholder="What would you like to know about your documents?"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    className="min-h-[120px] resize-none"
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        handleAskQuestion();
                      }
                    }}
                  />
                  <Button
                    onClick={handleAskQuestion}
                    disabled={loading || documents.length === 0}
                    className="w-full bg-gradient-to-r from-blue-500 to-indigo-600 hover:from-blue-600 hover:to-indigo-700"
                  >
                    {loading ? (
                      <>
                        <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                        Thinking...
                      </>
                    ) : (
                      <>
                        <Search className="w-4 h-4 mr-2" />
                        Ask Question
                      </>
                    )}
                  </Button>
                </CardContent>
              </Card>

              {/* Answer Display */}
              <Card className="bg-white/70 backdrop-blur-sm">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <MessageCircle className="w-5 h-5" />
                    AI Response
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {answer ? (
                    <ScrollArea className="h-[400px] pr-4">
                      <div className="space-y-4">
                        {/* Answer */}
                        <div className="p-4 bg-blue-50 rounded-lg">
                          <p className="text-gray-800 leading-relaxed">
                            {answer.answer}
                          </p>
                          {answer.confidence > 0 && (
                            <div className="mt-3">
                              <div className="flex items-center gap-2 text-sm text-gray-600 mb-1">
                                <span>Confidence:</span>
                                <span>{Math.round(answer.confidence * 100)}%</span>
                              </div>
                              <Progress value={answer.confidence * 100} className="h-2" />
                            </div>
                          )}
                        </div>

                        {/* Citations */}
                        {answer.citations && answer.citations.length > 0 && (
                          <div>
                            <h4 className="font-medium text-gray-900 mb-2">Citations:</h4>
                            <div className="space-y-2">
                              {answer.citations.map((citation, index) => (
                                <div
                                  key={index}
                                  className="p-3 bg-gray-50 rounded border-l-4 border-blue-500"
                                >
                                  <div className="flex items-center gap-2 mb-1">
                                    <Badge variant="outline">
                                      {citation.document_name}
                                    </Badge>
                                    <span className="text-sm text-gray-600">
                                      Page {citation.page_number}
                                    </span>
                                  </div>
                                  <p className="text-sm text-gray-700">
                                    {citation.chunk_content}
                                  </p>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Related Excerpts */}
                        {answer.related_excerpts && answer.related_excerpts.length > 0 && (
                          <div>
                            <Separator className="my-4" />
                            <h4 className="font-medium text-gray-900 mb-2">
                              Related Excerpts:
                            </h4>
                            <div className="space-y-2">
                              {answer.related_excerpts.map((excerpt, index) => (
                                <div
                                  key={index}
                                  className="p-3 bg-green-50 rounded border-l-4 border-green-500"
                                >
                                  <div className="flex items-center gap-2 mb-1">
                                    <Badge variant="outline">
                                      {excerpt.document_name}
                                    </Badge>
                                    <span className="text-sm text-gray-600">
                                      Page {excerpt.page_number}
                                    </span>
                                  </div>
                                  <p className="text-sm text-gray-700">
                                    {excerpt.content}
                                  </p>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    </ScrollArea>
                  ) : (
                    <div className="text-center py-12">
                      <div className="flex justify-center mb-4">
                        <div className="p-4 bg-gray-100 rounded-full">
                          <MessageCircle className="w-8 h-8 text-gray-400" />
                        </div>
                      </div>
                      <p className="text-gray-500">
                        Ask a question to see the AI response here
                      </p>
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </TabsContent>
        </Tabs>

        {/* Error Alert */}
        {error && (
          <Alert className="bg-red-50 border-red-200 fixed bottom-4 right-4 max-w-md">
            <AlertCircle className="h-4 w-4 text-red-600" />
            <AlertDescription className="text-red-800">{error}</AlertDescription>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setError("")}
              className="absolute top-2 right-2 h-6 w-6 p-0 text-red-600 hover:text-red-800"
            >
              ×
            </Button>
          </Alert>
        )}
      </div>

      <div>
        <h1>StudyMate Adaptive Learning</h1>
        <Flashcard userId={userId} />
        <MicroChallenge userId={userId} />
      </div>
    </div>
  );
}

export default App;