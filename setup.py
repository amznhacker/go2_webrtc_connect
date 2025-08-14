from setuptools import setup, find_packages

setup(
    name='go2-webrtc-connect',
    version='1.0.0',
    author='legion1581',
    author_email='legion1581@gmail.com',
    packages=find_packages(),
    install_requires=[
        'aiortc==1.9.0', 
        'pycryptodome',
        'opencv-python',
        'sounddevice',
        'pyaudio',
        'requests',
        'wasmtime',
        'flask-socketio',
        'lz4',
        'pydub',
        'numpy',
        'pyzbar'
    ],
    extras_require={
        'dev': [
            'pytest>=6.0',
            'pytest-asyncio>=0.18.0',
            'pytest-cov>=2.0',
            'black>=21.0',
            'flake8>=3.8',
            'mypy>=0.800'
        ],
        'test': [
            'pytest>=6.0',
            'pytest-asyncio>=0.18.0',
            'pytest-cov>=2.0'
        ]
    },
    entry_points={
        'console_scripts': [
            'go2-cli=go2_webrtc_driver.cli:main',
            'go2-vision=go2_webrtc_driver.cli_vision:main',
        ],
    }
)
