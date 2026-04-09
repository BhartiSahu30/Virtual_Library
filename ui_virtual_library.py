from PyQt5 import QtCore, QtGui, QtWidgets

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        MainWindow.setObjectName("MainWindow")
        MainWindow.resize(760, 600)
        self.centralwidget = QtWidgets.QWidget(MainWindow)
        self.verticalLayout = QtWidgets.QVBoxLayout(self.centralwidget)

        self.titleLabel = QtWidgets.QLabel("Virtual Library")
        font = QtGui.QFont()
        font.setPointSize(18)
        font.setBold(True)
        self.titleLabel.setFont(font)
        self.titleLabel.setAlignment(QtCore.Qt.AlignCenter)
        self.verticalLayout.addWidget(self.titleLabel)

        search_layout = QtWidgets.QHBoxLayout()
        self.bookInput = QtWidgets.QLineEdit(self.centralwidget)
        self.bookInput.setPlaceholderText("Enter book name, author, or keywords")
        search_layout.addWidget(self.bookInput)
        self.searchButton = QtWidgets.QPushButton("Search")
        search_layout.addWidget(self.searchButton)
        self.verticalLayout.addLayout(search_layout)

        # Results area (scrollable)
        self.scrollArea = QtWidgets.QScrollArea(self.centralwidget)
        self.scrollArea.setWidgetResizable(True)
        self.scrollAreaWidgetContents = QtWidgets.QWidget()
        self.scrollAreaLayout = QtWidgets.QVBoxLayout(self.scrollAreaWidgetContents)
        self.scrollAreaLayout.addStretch()
        self.scrollArea.setWidget(self.scrollAreaWidgetContents)
        self.verticalLayout.addWidget(self.scrollArea)

        # Status bar
        self.statusLabel = QtWidgets.QLabel("Ready")
        self.verticalLayout.addWidget(self.statusLabel)

        MainWindow.setCentralWidget(self.centralwidget)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)
